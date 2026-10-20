from datetime import datetime
from typing import Any, ClassVar
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    MetaData,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Fixed constraint names, so tests and later migrations can refer to them.
NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "ix": "ix_%(column_0_label)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map: ClassVar[dict[Any, Any]] = {str: Text, datetime: DateTime(timezone=True)}


def uuidv7_pk() -> Mapped[UUID]:
    # uuidv7() is built into Postgres 18. Ids are time-ordered and not guessable.
    return mapped_column(primary_key=True, server_default=text("uuidv7()"))


def created_at() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lowercase"),)

    id: Mapped[UUID] = uuidv7_pk()
    email: Mapped[str | None] = mapped_column(unique=True)
    display_name: Mapped[str | None]
    # IANA name such as Asia/Kolkata. The API validates it.
    timezone: Mapped[str] = mapped_column(server_default="UTC")
    created_at: Mapped[datetime] = created_at()


class AuthToken(Base):
    # Magic sign-in links. No FK to users: the email may not have an account yet.
    __tablename__ = "auth_tokens"
    __table_args__ = (
        CheckConstraint("octet_length(token_hash) = 32", name="token_hash_sha256"),
        CheckConstraint("purpose IN ('sign_in')", name="purpose_known"),
        CheckConstraint("expires_at > created_at", name="expires_after_created"),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )

    id: Mapped[UUID] = uuidv7_pk()
    email: Mapped[str]
    # SHA-256 of the token. The raw token is never stored.
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    purpose: Mapped[str]
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at()


class LinkedAccount(Base):
    __tablename__ = "linked_accounts"
    __table_args__ = (
        UniqueConstraint("provider", "provider_user_id"),
        CheckConstraint("provider IN ('lichess')", name="provider_known"),
    )

    id: Mapped[UUID] = uuidv7_pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str]
    provider_user_id: Mapped[str]
    username: Mapped[str]
    # Drives the incremental `since` import.
    last_synced_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at()
