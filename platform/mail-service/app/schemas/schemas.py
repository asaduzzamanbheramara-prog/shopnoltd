from pydantic import BaseModel, Field


class DomainIn(BaseModel):
    name: str = Field(min_length=3, max_length=253)


class MailboxIn(BaseModel):
    local_part: str
    quota_mb: int = 1024
    owner_user_id: str | None = None


class MailboxOwnerIn(BaseModel):
    owner_user_id: str = Field(min_length=1, max_length=128)


class MailboxPasswordChangeIn(BaseModel):
    password: str = Field(
        min_length=16,
        max_length=256,
        pattern=r"^[^\x00-\x1f\x7f]+$",
    )


class MailboxActionCompleteIn(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    password: str = Field(
        min_length=16,
        max_length=256,
        pattern=r"^[^\x00-\x1f\x7f]+$",
    )
