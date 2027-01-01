"""Narrow DMS 15.1 sidecar. No Kubernetes API access and no shell execution."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import imaplib
import json
import logging
import os
import re
import secrets
import ssl
import time
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from passlib.hash import sha512_crypt

LOG = logging.getLogger("mail-provisioner")
CONFIG_DIR = Path(os.getenv("DMS_CONFIG_DIR", "/tmp/docker-mailserver"))
LOCK_PATH = CONFIG_DIR / "check-for-changes.sh.lock"
ACCOUNTS_PATH = CONFIG_DIR / "postfix-accounts.cf"
QUOTAS_PATH = CONFIG_DIR / "dovecot-quotas.cf"
OPERATIONS_PATH = CONFIG_DIR / "mail-provisioner-operations.json"
MAX_BODY = 8192
MAX_CONFIG = 8 * 1024 * 1024
LOCK_WAIT_SECONDS = 5.0
IMAP_WAIT_SECONDS = 10.0
MAX_QUOTA_MB = 10240
TOKEN = os.getenv("AGENT_BEARER_TOKEN", "")
FINGERPRINT_KEY = os.getenv("OPERATION_FINGERPRINT_KEY", "")
DOMAIN_AUTHORIZATION_KEY = os.getenv("DOMAIN_AUTHORIZATION_KEY", "")
QUOTAS_ENABLED = os.getenv("DMS_QUOTAS_ENABLED", "0") == "1"

Address = Annotated[str, StringConstraints(min_length=6, max_length=254, strip_whitespace=False)]
Password = Annotated[str, StringConstraints(min_length=16, max_length=256, strip_whitespace=False, pattern=r"^[^\x00-\x1f\x7f]+$")]
OperationId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}$")]

class MailboxRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    address: Address
    password: Password
    quota_mb: int = Field(ge=1, le=MAX_QUOTA_MB, strict=True)
    operation_id: OperationId
    domain_authorization: str = Field(default="", min_length=0, max_length=2048)

class PasswordChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    address: Address
    password: Password
    operation_id: OperationId
    domain_authorization: str = Field(default="", min_length=0, max_length=2048)

app = FastAPI(title="DMS mailbox provisioner", docs_url=None, redoc_url=None, openapi_url=None)

@app.exception_handler(RequestValidationError)
async def redact_validation_errors(_request: Request, _exc: RequestValidationError):
    from starlette.responses import JSONResponse
    # Pydantic validation details may echo the input value, including passwords.
    return JSONResponse({"detail": "invalid mailbox provisioning request"}, status_code=422)

_gate = asyncio.Semaphore(1)

@app.middleware("http")
async def limit_request_size(request: Request, call_next):
    if request.url.path in {"/v1/mailboxes", "/v1/mailboxes/password"}:
        raw = request.headers.get("content-length")
        if raw is None or not raw.isdigit() or int(raw) > MAX_BODY:
            from starlette.responses import JSONResponse
            return JSONResponse({"detail": "request size is invalid"}, status_code=413)
    return await call_next(request)

@app.get("/healthz")
async def healthz():
    if not TOKEN or len(TOKEN) < 32 or not FINGERPRINT_KEY or len(FINGERPRINT_KEY) < 32 or not DOMAIN_AUTHORIZATION_KEY or len(DOMAIN_AUTHORIZATION_KEY) < 32 or not QUOTAS_ENABLED:
        raise HTTPException(503, "provisioner is not configured")
    return {"status": "ok"}

def _validate_address(address: str) -> tuple[str, str]:
    if not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/\x60{|}~-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+", address):
        raise ValueError("invalid mailbox address")
    local, domain = address.rsplit("@", 1)
    domain = domain.lower()
    if domain in {"shopnoltd.dpdns.org", "dpdns.org", "localhost"}:
        raise ValueError("platform domain is not eligible for customer mailbox provisioning")
    return f"{local}@{domain}".lower(), domain

def _validate_domain_authorization(token: str, address: str, operation_id: str, action: str) -> None:
    """Verify a short-lived HMAC authorization scoped to one domain and operation."""
    if not DOMAIN_AUTHORIZATION_KEY or len(DOMAIN_AUTHORIZATION_KEY) < 32:
        raise ValueError("domain authorization is not configured")
    try:
        encoded, supplied = token.split(".", 1)
        expected = __import__("base64").urlsafe_b64encode(
            hmac.new(DOMAIN_AUTHORIZATION_KEY.encode(), encoded.encode(), hashlib.sha256).digest()
        ).rstrip(b"=").decode()
        if not hmac.compare_digest(expected, supplied):
            raise ValueError("invalid domain authorization signature")
        padded = encoded + "=" * (-len(encoded) % 4)
        claims = json.loads(__import__("base64").urlsafe_b64decode(padded.encode()))
        if not isinstance(claims, dict):
            raise ValueError("invalid authorization claims")
        _, domain = _validate_address(address)
        now = int(time.time())
        if (
            claims.get("iss") != "shopnoltd-mail-service"
            or claims.get("aud") != "dms-mail-provisioner"
            or claims.get("domain") != domain
            or claims.get("operation_id") != operation_id
            or claims.get("action") != action
            or not isinstance(claims.get("tenant_id"), str) or not claims["tenant_id"]
            or not isinstance(claims.get("owner_user_id"), str) or not claims["owner_user_id"]
            or not isinstance(claims.get("iat"), int) or not isinstance(claims.get("exp"), int)
            or claims["iat"] > now + 30 or claims["exp"] < now or claims["exp"] - claims["iat"] > 180
        ):
            raise ValueError("domain authorization scope is invalid or expired")
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("domain authorization is invalid or expired") from exc


def _read(path: Path) -> str:
    if not path.exists():
        return ""
    if path.stat().st_size > MAX_CONFIG:
        raise RuntimeError("configuration file exceeds size limit")
    return path.read_text(encoding="utf-8")

def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
        os.chmod(path, 0o600)
        dir_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass

class ConfigLock:
    """DMS-compatible O_EXCL lock; never proceeds unlocked or reaps stale locks."""
    def __init__(self, timeout: float = LOCK_WAIT_SECONDS):
        self.timeout = timeout
        self.owner = secrets.token_hex(16)
        self.held = False

    def __enter__(self):
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            try:
                fd = os.open(LOCK_PATH, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w", encoding="ascii") as stream:
                    stream.write(self.owner + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                self.held = True
                return self
            except FileExistsError:
                time.sleep(0.1)
        raise TimeoutError("DMS configuration lock is busy")

    def __exit__(self, *_):
        if self.held:
            try:
                if LOCK_PATH.read_text(encoding="ascii").strip() == self.owner:
                    LOCK_PATH.unlink()
            finally:
                self.held = False

def _load_operations() -> dict:
    raw = _read(OPERATIONS_PATH)
    if not raw:
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict) or len(data) > 10000 or any(not isinstance(v, dict) for v in data.values()):
        raise RuntimeError("operation ledger is invalid")
    return data

def _parse_account_lines(content: str) -> dict[str, str]:
    result = {}
    for line in content.splitlines():
        if not line or line.lstrip().startswith("#"):
            continue
        address, sep, remainder = line.partition("|")
        if not sep:
            raise RuntimeError("DMS account file contains an invalid entry")
        key = address.strip().lower()
        if key in result:
            raise RuntimeError("DMS account file contains duplicate entries")
        result[key] = remainder
    return result

def _parse_quota_lines(content: str) -> dict[str, str]:
    result = {}
    for line in content.splitlines():
        if not line or line.lstrip().startswith("#"):
            continue
        address, sep, quota = line.partition(":")
        if not sep or not quota:
            raise RuntimeError("DMS quota file contains an invalid entry")
        key = address.strip().lower()
        if key in result:
            raise RuntimeError("DMS quota file contains duplicate entries")
        result[key] = quota.strip()
    return result


def _upsert_line(content: str, address: str, separator: str, value: str) -> str:
    """Replace one exact account/quota key while preserving all unrelated lines."""
    output = []
    found = False
    for line in content.splitlines():
        if line and not line.lstrip().startswith("#"):
            key, sep, _ = line.partition(separator)
            if sep and key.strip().lower() == address:
                if found:
                    raise RuntimeError("configuration contains duplicate target entries")
                output.append(f"{address}{separator}{value}")
                found = True
                continue
        output.append(line)
    if not found:
        output.append(f"{address}{separator}{value}")
    return "\n".join(output) + "\n"

def _check_alias_collision(address: str) -> None:
    aliases = _read(CONFIG_DIR / "postfix-virtual.cf")
    for line in aliases.splitlines():
        if not line or line.lstrip().startswith("#"):
            continue
        alias = line.split(None, 1)[0].strip().lower()
        if alias == address:
            raise ValueError("mailbox address conflicts with an alias")

def _apply_request(req: MailboxRequest) -> tuple[str, bool]:
    address, _ = _validate_address(req.address)
    if not QUOTAS_ENABLED:
        raise RuntimeError("DMS quota enforcement is not enabled")
    with ConfigLock():
        accounts = _parse_account_lines(_read(ACCOUNTS_PATH))
        quotas = _parse_quota_lines(_read(QUOTAS_PATH))
        operations = _load_operations()
        password_hash = "{SHA512-CRYPT}" + sha512_crypt.using(rounds=5000).hash(req.password)
        fingerprint = hmac.new(
            FINGERPRINT_KEY.encode("utf-8"),
            f"{address}\n{req.quota_mb}\n{req.password}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        prior = operations.get(req.operation_id)
        if prior:
            if prior.get("address") != address or not hmac.compare_digest(str(prior.get("fingerprint", "")), fingerprint) or prior.get("quota_mb") != req.quota_mb:
                raise ValueError("operation ID was reused with different parameters")
            existing_hash = accounts.get(address)
            if existing_hash:
                stored_hash = existing_hash.split("|", 1)[0]
                if stored_hash.startswith("{SHA512-CRYPT}"):
                    stored_hash = stored_hash[len("{SHA512-CRYPT}"):]
                if not sha512_crypt.verify(req.password, stored_hash):
                    raise ValueError("existing mailbox credential does not match this operation")
            else:
                accounts[address] = password_hash
            expected_quota = f"{req.quota_mb}M"
            if quotas.get(address) != expected_quota:
                quotas[address] = expected_quota
            account_content = _upsert_line(_read(ACCOUNTS_PATH), address, "|", accounts[address])
            quota_content = _upsert_line(_read(QUOTAS_PATH), address, ":", expected_quota)
            _atomic_write(ACCOUNTS_PATH, account_content)
            _atomic_write(QUOTAS_PATH, quota_content)
            prior["state"] = "applied"
            _atomic_write(OPERATIONS_PATH, json.dumps(operations, sort_keys=True, separators=(",", ":")) + "\n")
            return address, True
        if address in accounts:
            raise ValueError("mailbox already exists under another operation")
        _check_alias_collision(address)
        operations[req.operation_id] = {
            "address": address,
            "quota_mb": req.quota_mb,
            "fingerprint": fingerprint,
            "state": "prepared",
        }
        _atomic_write(OPERATIONS_PATH, json.dumps(operations, sort_keys=True, separators=(",", ":")) + "\n")
        accounts[address] = password_hash
        quotas[address] = f"{req.quota_mb}M"
        _atomic_write(ACCOUNTS_PATH, _upsert_line(_read(ACCOUNTS_PATH), address, "|", password_hash))
        _atomic_write(QUOTAS_PATH, _upsert_line(_read(QUOTAS_PATH), address, ":", f"{req.quota_mb}M"))
        operations[req.operation_id]["state"] = "applied"
        _atomic_write(OPERATIONS_PATH, json.dumps(operations, sort_keys=True, separators=(",", ":")) + "\n")
        return address, False

def _apply_password_change(req: PasswordChangeRequest) -> tuple[str, bool]:
    """Idempotently replace an existing DMS password without shell/argv exposure."""
    address, _ = _validate_address(req.address)
    with ConfigLock():
        raw_accounts = _read(ACCOUNTS_PATH)
        accounts = _parse_account_lines(raw_accounts)
        if address not in accounts:
            raise ValueError("mailbox does not exist")
        operations = _load_operations()
        fingerprint = hmac.new(
            FINGERPRINT_KEY.encode("utf-8"),
            f"password-reset\n{address}\n{req.password}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        prior = operations.get(req.operation_id)
        replay = prior is not None
        if prior:
            if prior.get("kind") != "password_reset" or prior.get("address") != address or not hmac.compare_digest(str(prior.get("fingerprint", "")), fingerprint):
                raise ValueError("operation ID was already used with different parameters")
        else:
            operations[req.operation_id] = {
                "kind": "password_reset",
                "address": address,
                "fingerprint": fingerprint,
                "state": "prepared",
            }
            _atomic_write(OPERATIONS_PATH, json.dumps(operations, sort_keys=True, separators=(",", ":")) + "\n")
        current = accounts[address].split("|", 1)[0]
        if current.startswith("{SHA512-CRYPT}"):
            current = current[len("{SHA512-CRYPT}"):]
        if not sha512_crypt.verify(req.password, current):
            new_hash = "{SHA512-CRYPT}" + sha512_crypt.using(rounds=5000).hash(req.password)
            _atomic_write(ACCOUNTS_PATH, _upsert_line(raw_accounts, address, "|", new_hash))
        operations[req.operation_id]["state"] = "applied"
        _atomic_write(OPERATIONS_PATH, json.dumps(operations, sort_keys=True, separators=(",", ":")) + "\n")
        return address, replay


def _imap_authenticates(address: str, password: str) -> bool:
    context = ssl._create_unverified_context()
    connection = None
    try:
        connection = imaplib.IMAP4_SSL("127.0.0.1", 993, ssl_context=context, timeout=2)
        typ, _ = connection.login(address, password)
        return typ == "OK"
    except (OSError, imaplib.IMAP4.error, ssl.SSLError):
        return False
    finally:
        if connection is not None:
            try:
                connection.logout()
            except Exception:
                pass

async def _wait_for_auth(address: str, password: str) -> bool:
    deadline = time.monotonic() + IMAP_WAIT_SECONDS
    while time.monotonic() < deadline:
        if await asyncio.to_thread(_imap_authenticates, address, password):
            return True
        await asyncio.sleep(1.0)
    return False

@app.post("/v1/mailboxes")
async def create_mailbox(payload: MailboxRequest, authorization: Annotated[str | None, Header()] = None):
    if not TOKEN or len(TOKEN) < 32 or not FINGERPRINT_KEY or len(FINGERPRINT_KEY) < 32 or not DOMAIN_AUTHORIZATION_KEY or len(DOMAIN_AUTHORIZATION_KEY) < 32 or not QUOTAS_ENABLED:
        raise HTTPException(503, "provisioner is not configured")
    if not hmac.compare_digest(authorization or "", f"Bearer {TOKEN}"):
        raise HTTPException(401, "unauthorized")
    try:
        _validate_domain_authorization(payload.domain_authorization, payload.address, payload.operation_id, "create")
    except ValueError as exc:
        raise HTTPException(403, "verified-domain authorization is invalid or expired") from exc
    try:
        await asyncio.wait_for(_gate.acquire(), timeout=2.0)
    except TimeoutError as exc:
        raise HTTPException(503, "provisioner is busy") from exc
    try:
        try:
            address, replay = await asyncio.to_thread(_apply_request, payload)
        except TimeoutError as exc:
            raise HTTPException(503, "DMS configuration lock is busy") from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        except (OSError, RuntimeError, json.JSONDecodeError) as exc:
            LOG.error("DMS provisioning failed (%s)", type(exc).__name__)
            raise HTTPException(503, "DMS provisioning could not be applied") from exc
        if not await _wait_for_auth(address, payload.password):
            raise HTTPException(503, "DMS has not confirmed mailbox authentication")
        return {"status": "created", "address": address, "operation_id": payload.operation_id, "replayed": replay}
    finally:
        _gate.release()


@app.post("/v1/mailboxes/password")
async def change_mailbox_password(payload: PasswordChangeRequest, authorization: Annotated[str | None, Header()] = None):
    if not TOKEN or len(TOKEN) < 32 or not FINGERPRINT_KEY or len(FINGERPRINT_KEY) < 32 or not DOMAIN_AUTHORIZATION_KEY or len(DOMAIN_AUTHORIZATION_KEY) < 32 or not QUOTAS_ENABLED:
        raise HTTPException(503, "provisioner is not configured")
    if not hmac.compare_digest(authorization or "", f"Bearer {TOKEN}"):
        raise HTTPException(401, "unauthorized")
    try:
        _validate_domain_authorization(payload.domain_authorization, payload.address, payload.operation_id, "password_change")
    except ValueError as exc:
        raise HTTPException(403, "verified-domain authorization is invalid or expired") from exc
    try:
        await asyncio.wait_for(_gate.acquire(), timeout=2.0)
    except TimeoutError as exc:
        raise HTTPException(503, "provisioner is busy") from exc
    try:
        try:
            address, replay = await asyncio.to_thread(_apply_password_change, payload)
        except TimeoutError as exc:
            raise HTTPException(503, "DMS configuration lock is busy") from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        except (OSError, RuntimeError, json.JSONDecodeError) as exc:
            LOG.error("DMS password change failed (%s)", type(exc).__name__)
            raise HTTPException(503, "DMS password change could not be applied") from exc
        if not await _wait_for_auth(address, payload.password):
            raise HTTPException(503, "DMS has not confirmed mailbox authentication")
        return {"status": "updated", "address": address, "operation_id": payload.operation_id, "replayed": replay}
    finally:
        _gate.release()
