from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ChatSessionCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ChatSessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str | None
    created_at: datetime
    updated_at: datetime


class ChatCitation(BaseModel):
    source_type: str
    source_id: str
    title: str
    chunk_index: int | None = None


class ChatMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: str
    content: str
    citations: list[dict[str, object]] | None
    model_name: str | None
    created_at: datetime


class ChatMessageCreate(BaseModel):
    model_config = {"str_strip_whitespace": True}
    content: str = Field(min_length=1, max_length=4000)


class ChatMessageResponse(BaseModel):
    assistant_message: ChatMessageRead
