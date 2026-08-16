from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from datetime import datetime


class WebhookUser(BaseModel):
    user_id: str
    username: str


class WebhookCommentData(BaseModel):
    comment_id: str
    post_id: Optional[str] = None
    text: Optional[str] = None
    created_at: Optional[datetime] = None
    user: Optional[WebhookUser] = Field(None, alias="from")

    model_config = {
        "populate_by_name": True
    }


class WebhookPayload(BaseModel):
    event_id: str
    event_type: str
    sent_at: Optional[datetime] = None
    data: Dict[str, Any]
