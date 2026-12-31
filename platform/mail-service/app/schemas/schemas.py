from pydantic import BaseModel, Field


class DomainIn(BaseModel):
    name: str


class MailboxIn(BaseModel):
    # Keep provider-facing local-parts conservative and predictable. The
    # negative lookahead rejects consecutive dots; start/end must be alphanumeric.
    local_part: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^(?!.*\.\.)[a-z0-9](?:[a-z0-9._+-]{0,62}[a-z0-9])?$",
    )
    quota_mb: int = 1024
    owner_user_id: str | None = None


class MailboxOwnerIn(BaseModel):
    owner_user_id: str = Field(min_length=1, max_length=128)
