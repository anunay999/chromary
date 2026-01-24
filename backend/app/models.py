import enum
import uuid
from datetime import datetime, timezone

from pydantic import EmailStr
from sqlalchemy import Column
from sqlalchemy.types import JSON
from sqlmodel import Field, Relationship, SQLModel


# Shared properties
class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on creation
class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserRegister(SQLModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on update, all are optional
class UserUpdate(UserBase):
    email: EmailStr | None = Field(default=None, max_length=255)  # type: ignore
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# Database model, database table inferred from class name
class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    items: list["Item"] = Relationship(back_populates="owner", cascade_delete=True)


# Properties to return via API, id is always required
class UserPublic(UserBase):
    id: uuid.UUID


class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: int


# Shared properties
class ItemBase(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)


# Properties to receive on item creation
class ItemCreate(ItemBase):
    pass


# Properties to receive on item update
class ItemUpdate(ItemBase):
    title: str | None = Field(default=None, min_length=1, max_length=255)  # type: ignore


# Database model, database table inferred from class name
class Item(ItemBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE"
    )
    owner: User | None = Relationship(back_populates="items")


# Properties to return via API, id is always required
class ItemPublic(ItemBase):
    id: uuid.UUID
    owner_id: uuid.UUID


class ItemsPublic(SQLModel):
    data: list[ItemPublic]
    count: int


# Generic message
class Message(SQLModel):
    message: str


# JSON payload containing access token
class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


# Contents of JWT token
class TokenPayload(SQLModel):
    sub: str | None = None


class NewPassword(SQLModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


# Browser Instance Status Enum
class BrowserStatus(str, enum.Enum):
    PENDING = "pending"  # Created, not yet provisioned
    RUNNING = "running"  # Browser is active
    SLEEPING = "sleeping"  # Idle timeout reached, can be woken
    STOPPED = "stopped"  # Gracefully terminated
    ERROR = "error"  # Failed state


# Shared properties for BrowserInstance
class BrowserInstanceBase(SQLModel):
    idle_timeout_seconds: int = Field(default=300, ge=60, le=3600)
    max_lifetime_seconds: int = Field(default=3600, ge=300, le=86400)
    browser_config: dict | None = Field(default=None, sa_column=Column(JSON))


# Properties to receive on browser instance creation
class BrowserInstanceCreate(BrowserInstanceBase):
    pass


# Properties to receive on browser instance update
class BrowserInstanceUpdate(SQLModel):
    idle_timeout_seconds: int | None = Field(default=None, ge=60, le=3600)
    browser_config: dict | None = None


# Database model for browser instances
class BrowserInstance(BrowserInstanceBase, table=True):
    __tablename__ = "browser_instance"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    status: BrowserStatus = Field(default=BrowserStatus.PENDING)
    websocket_url: str | None = Field(default=None, max_length=512)

    # Process management fields (Phase 2)
    process_id: int | None = Field(default=None)  # OS process ID
    cdp_port: int | None = Field(default=None)  # Chrome DevTools Protocol port
    error_message: str | None = Field(default=None, max_length=1024)  # Error details

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    last_activity_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    expires_at: datetime | None = Field(default=None)


# Properties to return via API
class BrowserInstancePublic(BrowserInstanceBase):
    id: uuid.UUID
    status: BrowserStatus
    websocket_url: str | None
    process_id: int | None
    cdp_port: int | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    last_activity_at: datetime
    expires_at: datetime | None


class BrowserInstancesPublic(SQLModel):
    data: list[BrowserInstancePublic]
    count: int
