import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, JSONBType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.user import User


class ChatSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "chat_sessions"
    __table_args__ = (
        CheckConstraint("language IN ('en', 'hi', 'mr')", name="ck_chat_sessions_language"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    language: Mapped[str] = mapped_column(String(5), nullable=False, default="en")
    title: Mapped[str] = mapped_column(
        String(140), nullable=False, default="Kisan Sahayak Chat"
    )

    user: Mapped["User"] = relationship(back_populates="chat_sessions")
    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )


class ChatMessage(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("sender IN ('user', 'assistant')", name="ck_chat_messages_sender"),
        CheckConstraint("language IN ('en', 'hi', 'mr')", name="ck_chat_messages_language"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    sender: Mapped[str] = mapped_column(String(15), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(5), nullable=False)
    tool_calls_used: Mapped[list[Any]] = mapped_column(
        JSONBType, nullable=False, default=list
    )
    data_sources: Mapped[list[Any]] = mapped_column(
        JSONBType, nullable=False, default=list
    )
    contains_demo_data: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    session: Mapped["ChatSession"] = relationship(back_populates="messages")
