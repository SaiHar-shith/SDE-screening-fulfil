# backend/app/schemas/webhook.py
from typing import Optional, List, Any
from datetime import datetime
from pydantic import BaseModel, HttpUrl, Field

class WebhookBase(BaseModel):
    url: HttpUrl
    secret: Optional[str] = None
    events: Optional[List[str]] = Field(default_factory=lambda: ["import.complete"])
    active: Optional[bool] = True

class WebhookCreate(WebhookBase):
    pass

class WebhookUpdate(BaseModel):
    url: Optional[HttpUrl]
    secret: Optional[str]
    events: Optional[List[str]]
    active: Optional[bool]

class WebhookOut(WebhookBase):
    id: int
    last_status: Optional[int]
    failure_count: int
    created_at: datetime
    updated_at: Optional[datetime]

    class Config:
        orm_mode = True

class WebhookAttemptOut(BaseModel):
    id: int
    webhook_id: int
    event: str
    payload: Optional[Any]
    status_code: Optional[int]
    response_text: Optional[str]
    response_headers: Optional[Any]
    attempt_number: int
    success: bool
    attempted_at: datetime

    class Config:
        orm_mode = True
