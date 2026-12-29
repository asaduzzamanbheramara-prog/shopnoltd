#!/usr/bin/env bash
set -euo pipefail

# Usage:
#   cp .env.ai-providers.example .env.ai-providers.local
#   chmod +x scripts/apply-ai-provider-secrets.sh
#   scripts/apply-ai-provider-secrets.sh .env.ai-providers.local
#
# The helper never prints secret values. It patches only provider keys and the
# dedicated runtime secrets needed by LiteLLM and Code Server.

ENV_FILE="${1:-.env.ai-providers.local}"
if [[ ! -f "$ENV_FILE" ]]; then
  echo "ERROR: missing $ENV_FILE" >&2
  echo "Copy .env.ai-providers.example to .env.ai-providers.local and fill it locally." >&2
  exit 1
fi

command -v kubectl >/dev/null || { echo "ERROR: kubectl is required" >&2; exit 1; }
command -v python3 >/dev/null || { echo "ERROR: python3 is required" >&2; exit 1; }

# Validate every required input and target before the first mutation. This keeps
# a missing workload key/database URL from leaving a partially updated cluster.
readarray -t VIRTUAL_KEY_B64 < <(python3 - "$ENV_FILE" <<'PY'
import base64, sys
values = {}
for raw in open(sys.argv[1], encoding="utf-8"):
    line = raw.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    name, value = line.split("=", 1)
    values[name.strip()] = value.strip()
master = values.get("LITELLM_MASTER_KEY", "")
agent = values.get("AGENT_LITELLM_VIRTUAL_KEY", "")
code = values.get("CODE_SERVER_LITELLM_API_KEY", "")
if not agent or not code:
    raise SystemExit("ERROR: AGENT_LITELLM_VIRTUAL_KEY and CODE_SERVER_LITELLM_API_KEY are both required")
if agent == code or agent == master or code == master:
    raise SystemExit("ERROR: workload virtual keys must be distinct from each other and from LITELLM_MASTER_KEY")
print(base64.b64encode(agent.encode()).decode())
print(base64.b64encode(code.encode()).decode())
PY
)
if [[ "${#VIRTUAL_KEY_B64[@]}" -ne 2 ]]; then
  echo "ERROR: expected two distinct workload virtual keys" >&2
  exit 1
fi
kubectl -n shopno-platform get secret ai-platform-secret >/dev/null 2>&1 || {
  echo "ERROR: shopno-platform/ai-platform-secret is missing; refusing partial provisioning." >&2; exit 1;
}
AI_DATABASE_URL_B64="$(kubectl -n shopno-platform get secret ai-platform-secret -o jsonpath='{.data.DATABASE_URL}')"
if [[ -z "$AI_DATABASE_URL_B64" ]]; then
  echo "ERROR: shopno-platform/ai-platform-secret has no DATABASE_URL; refusing partial provisioning." >&2
  exit 1
fi
kubectl -n shopno-ai get secret litellm-provider-keys >/dev/null 2>&1 || {
  echo "ERROR: shopno-ai/litellm-provider-keys is missing; refusing to create a broad Secret from the local env file." >&2; exit 1;
}
kubectl -n shopno-apps get namespace >/dev/null 2>&1 || {
  echo "ERROR: shopno-apps namespace is missing; refusing partial provisioning." >&2; exit 1;
}

PATCH_JSON="$(python3 - "$ENV_FILE" <<'PY'
import base64
import json
import sys

path = sys.argv[1]
allowed = {
    "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "MISTRAL_API_KEY",
    "GROQ_API_KEY", "DEEPSEEK_API_KEY", "XAI_API_KEY", "COHERE_API_KEY",
    "OPENROUTER_API_KEY", "TOGETHERAI_API_KEY", "FIREWORKS_API_KEY",
    "PERPLEXITY_API_KEY", "CEREBRAS_API_KEY", "AI21_API_KEY",
    "SAMBANOVA_API_KEY", "REPLICATE_API_TOKEN", "HUGGINGFACE_API_KEY",
    "LITELLM_MASTER_KEY",
}
values = {}
for raw in open(path, encoding="utf-8"):
    line = raw.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    key = key.strip()
    value = value.strip()
    if key in allowed and value:
        values[key] = base64.b64encode(value.encode()).decode()
print(json.dumps({"data": values}, separators=(",", ":")))
PY
)"

if [[ "$PATCH_JSON" == '{"data":{}}' ]]; then
  echo "ERROR: no non-empty provider credentials found in $ENV_FILE" >&2
  exit 1
fi

# Patch the application secret if it already exists; do not replace unrelated
# database/Redis/auth settings stored in that Secret.
if kubectl -n shopno-platform get secret ai-platform-secret >/dev/null 2>&1; then
  kubectl -n shopno-platform patch secret ai-platform-secret --type merge -p "$PATCH_JSON" >/dev/null
  echo "PASS: patched shopno-platform/ai-platform-secret"
else
  echo "ERROR: shopno-platform/ai-platform-secret does not exist; refusing to create an incomplete application secret." >&2
  exit 1
fi

# LiteLLM uses the same provider-key names. Create/update only this dedicated
# secret; blank entries are never written.
if kubectl -n shopno-ai get secret litellm-provider-keys >/dev/null 2>&1; then
  kubectl -n shopno-ai patch secret litellm-provider-keys --type merge -p "$PATCH_JSON" >/dev/null
else
  echo "ERROR: shopno-ai/litellm-provider-keys disappeared after preflight; refusing unsafe creation." >&2
  exit 1
fi

# The catalog sync init container also needs the AI Platform database URL.
# Copy only that one existing secret key into the dedicated LiteLLM namespace;
# never print the value and never overwrite unrelated LiteLLM credentials.
AI_DATABASE_URL_B64="$(kubectl -n shopno-platform get secret ai-platform-secret -o jsonpath='{.data.DATABASE_URL}')"
if [[ -z "$AI_DATABASE_URL_B64" ]]; then
  echo "ERROR: shopno-platform/ai-platform-secret has no DATABASE_URL; refusing to create an unusable catalog sync." >&2
  exit 1
fi
DB_PATCH_JSON="$(python3 - "$AI_DATABASE_URL_B64" <<'PY'
import base64, json, sys
value = sys.argv[1]
base64.b64decode(value).decode()
print(json.dumps({"data": {"AI_DATABASE_URL": value}}, separators=(",", ":")))
PY
)"
kubectl -n shopno-ai patch secret litellm-provider-keys --type merge -p "$DB_PATCH_JSON" >/dev/null
echo "PASS: synchronized AI Platform database URL to shopno-ai/litellm-provider-keys as AI_DATABASE_URL"
# LiteLLM's catalog sync init container needs the AI platform database URL.
# Copy only that existing value into the dedicated LiteLLM secret; never print it.
AI_DB_B64="$(kubectl -n shopno-platform get secret ai-platform-secret -o jsonpath='{.data.DATABASE_URL}')"
if [[ -z "$AI_DB_B64" ]]; then
  echo "ERROR: ai-platform-secret/DATABASE_URL is missing" >&2
  exit 1
fi
# LiteLLM rejects SQLAlchemy async driver URLs, so normalize only the
# dedicated LiteLLM copy; the application secret remains unchanged.
LITELLM_DB_B64="$(python3 - "$AI_DB_B64" <<'PY'
import base64, sys
value = base64.b64decode(sys.argv[1]).decode()
value = value.replace("postgresql+asyncpg://", "postgresql://", 1)
print(base64.b64encode(value.encode()).decode())
PY
)"
kubectl -n shopno-ai patch secret litellm-provider-keys --type merge \
  -p "{\"data\":{\"DATABASE_URL\":\"$LITELLM_DB_B64\"}}" >/dev/null
echo "PASS: synchronized normalized LiteLLM DATABASE_URL"

# Agent and Code Server each receive a distinct, restricted LiteLLM virtual key.
# Never copy LITELLM_MASTER_KEY into either workload.
AGENT_KEY_B64="${VIRTUAL_KEY_B64[0]}"
CODE_SERVER_KEY_B64="${VIRTUAL_KEY_B64[1]}"
if kubectl -n shopno-apps get secret agent-service-litellm-virtual-key >/dev/null 2>&1; then
  kubectl -n shopno-apps patch secret agent-service-litellm-virtual-key --type merge \
    -p "{\"data\":{\"LITELLM_KEY\":\"$AGENT_KEY_B64\"}}" >/dev/null
else
  kubectl -n shopno-apps create secret generic agent-service-litellm-virtual-key \
    --from-file=LITELLM_KEY=<(printf '%s' "$AGENT_KEY_B64" | base64 -d) >/dev/null
fi
if kubectl -n shopno-apps get secret code-server-litellm-key >/dev/null 2>&1; then
  kubectl -n shopno-apps patch secret code-server-litellm-key --type merge \
    -p "{\"data\":{\"LITELLM_KEY\":\"$CODE_SERVER_KEY_B64\"}}" >/dev/null
else
  kubectl -n shopno-apps create secret generic code-server-litellm-key \
    --from-file=LITELLM_KEY=<(printf '%s' "$CODE_SERVER_KEY_B64" | base64 -d) >/dev/null
fi
unset AGENT_KEY_B64 CODE_SERVER_KEY_B64 VIRTUAL_KEY_B64
echo "PASS: synchronized separate Agent and Code Server virtual keys (values not displayed)"

echo "NOTE: restart the affected deployments after changing credentials."
