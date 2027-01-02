from pydantic import BaseModel, Field, field_validator


class DomainIn(BaseModel):
    name: str


class MailboxIn(BaseModel):
    # Rust regex (used by pydantic-core) does not support look-around.
    # Keep the character/length constraints in the schema and validate
    # consecutive dots separately for predictable API validation.
    local_part: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z0-9](?:[a-z0-9._+-]{0,62}[a-z0-9])?$",
    )
    quota_mb: int = 1024
    owner_user_id: str | None = None

    @field_validator("local_part")
    @classmethod
    def reject_consecutive_dots(cls, value: str) -> str:
        if ".." in value:
            raise ValueError("mailbox local-part cannot contain consecutive dots")
        return value


class MailboxOwnerIn(BaseModel):
    owner_user_id: str = Field(min_length=1, max_length=128)
