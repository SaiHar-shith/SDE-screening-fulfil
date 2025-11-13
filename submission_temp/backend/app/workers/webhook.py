# backend/app/workers/webhook_tasks.py
import os
import json
import time
import hmac
import hashlib
import requests

from celery import Task
from backend.app.workers.celery_app import app as celery_app
from backend.app.core.db import SessionLocal
from backend.app.models.webhook import Webhook, WebhookAttempt

# Config: retry attempts and timeouts
MAX_RETRIES = int(os.getenv("WEBHOOK_MAX_RETRIES", "5"))
REQUEST_TIMEOUT = int(os.getenv("WEBHOOK_REQUEST_TIMEOUT", "10"))  # seconds

def sign_payload(secret: str, body_bytes: bytes) -> str:
    # returns "sha256=<hex>"
    if not secret:
        return ""
    mac = hmac.new(secret.encode("utf-8"), body_bytes, hashlib.sha256)
    return "sha256=" + mac.hexdigest()

@celery_app.task(bind=True, name="deliver_webhook_task", max_retries=MAX_RETRIES, acks_late=True)
def deliver_webhook_task(self, webhook_id: int, event: str, payload: dict, attempt_number: int = 1):
    """
    Deliver webhook payload with HMAC signing (if secret present).
    Retries with exponential backoff on non-2xx responses or network errors.
    Stores attempt record in webhook_attempts table.
    """
    db = SessionLocal()
    try:
        wh = db.get(Webhook, webhook_id)
        if not wh:
            # nothing to do
            return {"status": "webhook-not-found"}

        if not wh.active:
            return {"status": "webhook-inactive"}

        body = json.dumps({
            "event": event,
            "payload": payload,
        }, ensure_ascii=False).encode("utf-8")

        headers = {
            "Content-Type": "application/json",
            "X-Webhook-Event": event
        }
        if wh.secret:
            headers["X-Hub-Signature-256"] = sign_payload(wh.secret, body)

        try:
            resp = requests.post(wh.url, data=body, headers=headers, timeout=REQUEST_TIMEOUT)
            status_code = resp.status_code
            text = resp.text
            resp_headers = dict(resp.headers)
            success = 200 <= status_code < 300
        except Exception as exc:
            status_code = None
            text = str(exc)
            resp_headers = {}
            success = False

        # record attempt
        attempt = WebhookAttempt(
            webhook_id=wh.id,
            event=event,
            payload=payload,
            status_code=status_code,
            response_text=text,
            response_headers=resp_headers,
            attempt_number=attempt_number,
            success=bool(success)
        )
        db.add(attempt)

        # update webhook metadata
        if success:
            wh.last_status = status_code
            wh.failure_count = 0
        else:
            wh.failure_count = (wh.failure_count or 0) + 1
            wh.last_status = status_code if status_code is not None else None

        db.add(wh)
        db.commit()

        if not success:
            # schedule retry if attempts left
            if attempt_number < MAX_RETRIES:
                # exponential backoff: min(2^attempt * 60, 3600) seconds
                countdown = min((2 ** attempt_number) * 60, 3600)
                # enqueue next attempt
                deliver_webhook_task.apply_async((webhook_id, event, payload, attempt_number + 1), countdown=countdown)
            else:
                # exhausted retries — leave record and return failed
                return {"status": "failed", "attempts": attempt_number}
        else:
            return {"status": "success", "status_code": status_code}

    except Exception as exc:
        db.rollback()
        # On unexpected exception, schedule retry if possible
        if attempt_number < MAX_RETRIES:
            countdown = min((2 ** attempt_number) * 60, 3600)
            deliver_webhook_task.apply_async((webhook_id, event, payload, attempt_number + 1), countdown=countdown)
            return {"status": "retry_scheduled", "attempt": attempt_number + 1}
        raise
    finally:
        db.close()
