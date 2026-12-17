import asyncio

from app.api import omnichannel_oauth as oauth


def test_google_report_token_requires_active_owned_social_connection(monkeypatch):
    class Result:
        def mappings(self):
            return self

        def all(self):
            return [{
                "provider_account_id": "561010886",
                "encrypted_access_token": "ciphertext",
                "encrypted_refresh_token": None,
                "token_expires_at": None,
                "status": "connected",
            }]

    class Session:
        query = ""

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def execute(self, query, params):
            self.query = str(query)
            assert params == {
                "tenant": "tenant-1",
                "user": "user-1",
                "platform": "ga4",
            }
            return Result()

    session = Session()
    monkeypatch.setattr(oauth, "SessionLocal", lambda: session)

    class Cipher:
        def decrypt(self, value):
            assert value == b"ciphertext"
            return b"access-token"

    monkeypatch.setattr(oauth, "_fernet", lambda: Cipher())

    token, account_id = asyncio.run(oauth._google_report_token(
        "ga4", {"sub": "user-1", "tenant_id": "tenant-1"}
    ))

    assert (token, account_id) == ("access-token", "561010886")
    assert "JOIN social_connections AS c" in session.query
    assert "c.owner_user_id=t.user_id" in session.query
    assert "c.status='connected'" in session.query
    assert "COALESCE(c.metadata->>'provider', t.provider)=t.provider" in session.query
