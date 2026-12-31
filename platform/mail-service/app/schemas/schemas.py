from pydantic import BaseModel, Field


class DomainIn(BaseModel):
    name: str


class DomainOwnerIn(BaseModel):
    owner_user_id: str = Field(min_length=1, max_length=128)
    is_free: bool = False


class MailboxIn(BaseModel):
    local_part: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9._+-]*$")
    quota_mb: int = Field(default=1024, gt=0)
    owner_user_id: str | None = Field(default=None, max_length=128)
    is_free: bool = False


class MailboxOwnerIn(BaseModel):
    owner_user_id: str = Field(min_length=1, max_length=128)
    is_free: bool = False
