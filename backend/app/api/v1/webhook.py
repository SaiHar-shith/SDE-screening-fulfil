# backend/app/api/v1/webhooks.py
from fastapi import APIRouter, Depends, HTTPException, status, Body
from sqlalchemy.orm import Session
from typing import List, Optional
from backend.app.core.db import get_db
from backend.app.models.webhook import Webhook, WebhookAttempt
from backend.app.schemas.webhook import (
    WebhookCreate, WebhookOut, WebhookUpdate, WebhookAttemptOut
)
from backend.app.workers.webhook_tasks import deliver_webhook_task

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

@router.post("", response_model=WebhookOut, status_code=status.HTTP_201_CREATED)
def create_webhook(payload: WebhookCreate, db: Session = Depends(get_db)):
    wh = Webhook(
        url=str(payload.url),
        secret=payload.secret,
        events=payload.events,
        active=bool(payload.active)
    )
    db.add(wh)
    db.commit()
    db.refresh(wh)
    return wh

@router.get("", response_model=List[WebhookOut])
def list_webhooks(db: Session = Depends(get_db), active: Optional[bool] = None):
    q = db.query(Webhook)
    if active is not None:
        q = q.filter(Webhook.active == active)
    return q.order_by(Webhook.id.desc()).all()

@router.get("/{webhook_id}", response_model=WebhookOut)
def get_webhook(webhook_id: int, db: Session = Depends(get_db)):
    wh = db.get(Webhook, webhook_id)
    if not wh:
        raise HTTPException(status_code=404, detail="Webhook not found")
    return wh

@router.put("/{webhook_id}", response_model=WebhookOut)
def update_webhook(webhook_id: int, payload: WebhookUpdate, db: Session = Depends(get_db)):
    wh = db.get(Webhook, webhook_id)
    if not wh:
        raise HTTPException(status_code=404, detail="Webhook not found")
    if payload.url is not None:
        wh.url = str(payload.url)
    if payload.secret is not None:
        wh.secret = payload.secret
    if payload.events is not None:
        wh.events = payload.events
    if payload.active is not None:
        wh.active = payload.active
    db.add(wh)
    db.commit()
    db.refresh(wh)
    return wh

@router.delete("/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_webhook(webhook_id: int, db: Session = Depends(get_db)):
    wh = db.get(Webhook, webhook_id)
    if not wh:
        raise HTTPException(status_code=404, detail="Webhook not found")
    db.delete(wh)
    db.commit()
    return

@router.post("/{webhook_id}/test", status_code=status.HTTP_202_ACCEPTED)
def test_webhook(webhook_id: int, event: str = Body("import.test"), payload: dict = Body(...), db: Session = Depends(get_db)):
    """
    Trigger a test webhook delivery. Enqueues a Celery task and returns 202.
    body example: {"foo":"bar"} (payload) and optional event param in body
    """
    wh = db.get(Webhook, webhook_id)
    if not wh:
        raise HTTPException(status_code=404, detail="Webhook not found")
    if not wh.active:
        raise HTTPException(status_code=400, detail="Webhook not active")
    # enqueue delivery task
    deliver_webhook_task.delay(webhook_id, event, payload, 1)
    return {"status": "enqueued"}

@router.get("/{webhook_id}/attempts", response_model=List[WebhookAttemptOut])
def list_attempts(webhook_id: int, db: Session = Depends(get_db), limit: int = 50):
    wh = db.get(Webhook, webhook_id)
    if not wh:
        raise HTTPException(status_code=404, detail="Webhook not found")
    q = db.query(WebhookAttempt).filter(WebhookAttempt.webhook_id == webhook_id).order_by(WebhookAttempt.attempted_at.desc()).limit(limit)
    return q.all()
