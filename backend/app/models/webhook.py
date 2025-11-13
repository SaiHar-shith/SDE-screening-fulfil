# backend/app/models/webhook.py
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, ForeignKey, JSON
)
from sqlalchemy.orm import relationship
from backend.app.core.db import Base

class Webhook(Base):
    __tablename__ = "webhooks"

    id = Column(Integer, primary_key=True, index=True)
    url = Column(Text, nullable=False)
    secret = Column(Text, nullable=True)  # HMAC secret (optional)
    events = Column(JSON, nullable=False, default=["import.complete"])  # list of event names
    active = Column(Boolean, default=True, nullable=False)
    last_status = Column(Integer, nullable=True)
    failure_count = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    attempts = relationship("WebhookAttempt", back_populates="webhook", cascade="all, delete-orphan")


class WebhookAttempt(Base):
    __tablename__ = "webhook_attempts"

    id = Column(Integer, primary_key=True, index=True)
    webhook_id = Column(Integer, ForeignKey("webhooks.id", ondelete="CASCADE"), nullable=False, index=True)
    event = Column(String(100), nullable=False)
    payload = Column(JSON, nullable=True)
    status_code = Column(Integer, nullable=True)
    response_text = Column(Text, nullable=True)
    response_headers = Column(JSON, nullable=True)
    attempt_number = Column(Integer, nullable=False, default=1)
    success = Column(Boolean, default=False, nullable=False)
    attempted_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    webhook = relationship("Webhook", back_populates="attempts")
