from pydantic import BaseModel, Field, field_validator


class DomainIn(BaseModel):
    # Pydantic v2 uses Rust's regex engine, which does not support look-around.
    # Length is enforced separately by Field; this pattern validates DNS labels.
    name: str = Field(
        min_length=3,
        max_length=253,
        pattern=r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$",
    )

    @field_validator("name", mode="before")
    @classmethod
    def normalize_domain_name(cls, value):
        if not isinstance(value, str):
            return value
        normalized = value.strip().lower()
        return normalized[:-1] if normalized.endswith(".") else normalized


class DomainOwnerIn(BaseModel):
    # Null/blank owner explicitly unassigns an existing domain.
    owner_user_id: str | None = Field(default=None, max_length=128)
    is_free: bool = False


class MailboxIn(BaseModel):
    local_part: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9._+-]*$")
    quota_mb: int = Field(default=1024, gt=0)
    owner_user_id: str | None = Field(default=None, max_length=128)
    is_free: bool = False


class MailboxOwnerIn(BaseModel):
    # Null/blank owner explicitly unassigns an existing mailbox.
    owner_user_id: str | None = Field(default=None, max_length=128)
    is_free: bool = False
