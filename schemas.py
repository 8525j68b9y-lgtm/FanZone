from pydantic import BaseModel, Field, field_validator
from typing import Optional, Literal

ALLOWED_EMOJIS = {"🔥", "😂", "💔", "👏", "😱", "🤔", "❤️", "😎"}


class ScoreUpdate(BaseModel):
    home_score: Optional[int] = Field(default=None, ge=0, le=99)
    away_score: Optional[int] = Field(default=None, ge=0, le=99)
    minute: Optional[int] = Field(default=None, ge=0, le=130)
    status: Optional[str] = Field(default=None, max_length=32)
    is_live: Optional[bool] = None

    @field_validator("status")
    @classmethod
    def status_ok(cls, v):
        if v is None:
            return v
        allowed = {"scheduled", "live", "finished", "postponed", "cancelled",
                   "in_progress", "ft", "ht", "1h", "2h", "ended"}
        if v.lower() not in allowed:
            raise ValueError(f"Недопустимый статус: {v}")
        return v.lower()


class ReactionIn(BaseModel):
    emoji: str = Field(min_length=1, max_length=8)

    @field_validator("emoji")
    @classmethod
    def emoji_ok(cls, v):
        if v not in ALLOWED_EMOJIS:
            raise ValueError(f"Эмодзи не из списка: {sorted(ALLOWED_EMOJIS)}")
        return v


class ReplyIn(BaseModel):
    content: str = Field(min_length=1, max_length=1000)

    @field_validator("content")
    @classmethod
    def strip_text(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("Сообщение не может быть пустым")
        return v
