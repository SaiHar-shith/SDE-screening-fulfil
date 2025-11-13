# backend/app/workers/tasks.py
import os
import csv
import json
from typing import List

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

# Celery app import (must match your celery_app setup)
from backend.app.workers.celery_app import app as celery_app

# DB and models
from backend.app.core.db import SessionLocal, engine
from backend.app.models.import_job import ImportJob, JobStatus
from backend.app.models.product import Product

# Redis publisher (synchronous) for worker
import redis

# psycopg2 will be used via engine.raw_connection()
# ensure psycopg2 is installed (psycopg2-binary is fine)
# Constants
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
redis_pub = redis.from_url(REDIS_URL, decode_responses=True)

CHUNK_SIZE = int(os.getenv("IMPORT_CHUNK_SIZE", "500"))
# default threshold to elect COPY path automatically (5MB)
COPY_THRESHOLD_BYTES = int(os.getenv("COPY_THRESHOLD_BYTES", str(5 * 1024 * 1024)))

def publish_job_event(job_id: str, payload: dict):
    channel = f"import:{job_id}"
    try:
        redis_pub.publish(channel, json.dumps(payload))
    except Exception as e:
        # Log but do not fail the task if publish fails
        print("Warning: redis publish failed:", e)

#
# Existing chunk-based processing (keeps backward compatibility)
#
def _process_chunk(db, batch: List[dict], job: ImportJob):
    """
    Upsert rows in 'batch' using SQLAlchemy session commits in batches.
    """
    skus_lower = [row["sku"].lower() for row in batch]
    existing = db.query(Product).filter(func.lower(Product.sku).in_(skus_lower)).all()
    existing_map = {p.sku.lower(): p for p in existing}

    to_insert = []
    for item in batch:
        key = item["sku"].lower()
        if key in existing_map:
            p = existing_map[key]
            # update fields
            if item.get("name"):
                p.name = item.get("name")
            if "description" in item and item.get("description") is not None:
                p.description = item.get("description")
            if "price" in item and item.get("price") is not None:
                p.price = item.get("price")
            db.add(p)
        else:
            newp = Product(
                sku=item["sku"],
                name=item.get("name") or "Unnamed",
                description=item.get("description") or None,
                price=item.get("price", 0.0),
                active=True,
            )
            to_insert.append(newp)

    if to_insert:
        try:
            db.bulk_save_objects(to_insert)
        except Exception:
            # fallback row-by-row
            for p in to_insert:
                try:
                    db.add(p)
                    db.commit()
                except Exception:
                    db.rollback()

    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()

    # update job progress & publish
    job.processed_rows = (job.processed_rows or 0) + len(batch)
    job.phase = "importing"
    job.status = JobStatus.importing
    db.add(job)
    db.commit()

    payload = {
        "id": job.id,
        "status": job.status.value if hasattr(job.status, "value") else str(job.status),
        "phase": job.phase,
        "total_rows": job.total_rows,
        "processed_rows": job.processed_rows,
        "error": job.error,
    }
    publish_job_event(job.id, payload)


@celery_app.task(bind=True, name="import_csv_task")
def import_csv_task(self, job_id: str, upload_path: str):
    """
    Existing chunked import path for smaller files or when COPY not selected.
    Bound task signature: (self, job_id, upload_path)
    """
    db = SessionLocal()
    try:
        job = db.get(ImportJob, job_id)
        if not job:
            return {"status": "job-not-found"}

        # parsing/validation
        job.status = JobStatus.parsing
        job.phase = "parsing"
        db.add(job); db.commit()

        # count total rows (exclude header)
        total = 0
        with open(upload_path, newline="", encoding="utf-8") as fh:
            reader = csv.reader(fh)
            total = sum(1 for _ in reader) - 1
        total = max(0, total)
        job.total_rows = total
        job.processed_rows = 0
        job.status = JobStatus.validating
        job.phase = "validating"
        db.add(job); db.commit()

        publish_job_event(job.id, {
            "id": job.id, "status": job.status.value if hasattr(job.status, "value") else str(job.status),
            "phase": job.phase, "total_rows": job.total_rows, "processed_rows": job.processed_rows
        })

        # process CSV with DictReader in batches
        with open(upload_path, newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            batch = []
            for row in reader:
                sku = (row.get("sku") or "").strip()
                if not sku:
                    # skip and record a small error
                    job.error = (job.error or "") + f"Missing SKU at approx row {job.processed_rows + len(batch) + 2}\n"
                    db.add(job); db.commit()
                    continue
                name = (row.get("name") or "").strip()
                description = (row.get("description") or "").strip()
                price_raw = (row.get("price") or "").strip() or "0"
                try:
                    price = float(price_raw)
                except Exception:
                    price = 0.0

                batch.append({"sku": sku, "name": name, "description": description, "price": price})

                if len(batch) >= CHUNK_SIZE:
                    _process_chunk(db, batch, job)
                    batch = []

            if batch:
                _process_chunk(db, batch, job)

        # finalize
        job.status = JobStatus.complete
        job.phase = "complete"
        db.add(job); db.commit()

        # --- start auto-notify webhooks snippet ---
        # enqueue webhook deliveries for subscribers of import.complete
        try:
            from backend.app.models.webhook import Webhook
            from backend.app.workers.webhook_tasks import deliver_webhook_task
            # small payload for webhook consumers
            payload = {"job_id": job.id, "total_rows": job.total_rows, "processed_rows": job.processed_rows}
            # query for active subscribers that include import.complete
            subs = db.query(Webhook).filter(Webhook.active == True).filter(Webhook.events.contains(["import.complete"])).all()
            for wh in subs:
                deliver_webhook_task.delay(wh.id, "import.complete", payload, 1)
        except Exception as _e:
            # log and continue - do not fail import on webhook errors
            print("webhook notify error:", _e)
        # --- end auto-notify webhooks snippet ---

        publish_job_event(job.id, {
            "id": job.id, "status": job.status.value if hasattr(job.status, "value") else str(job.status),
            "phase": job.phase, "total_rows": job.total_rows, "processed_rows": job.processed_rows
        })
        return {"status": "ok"}

    except Exception as exc:
        # mark job failed in DB and publish
        try:
            job = db.get(ImportJob, job_id)
            if job:
                job.status = JobStatus.failed
                job.phase = "failed"
                job.error = f"{type(exc).__name__}: {str(exc)}"
                db.add(job); db.commit()
                publish_job_event(job.id, {
                    "id": job.id, "status": job.status.value if hasattr(job.status, "value") else str(job.status),
                    "phase": job.phase, "error": job.error
                })
        except Exception:
            pass
        raise
    finally:
        db.close()



@celery_app.task(bind=True, name="copy_import_task")
def copy_import_task(self, job_id: str, upload_path: str):
    """
    COPY-based import: loads entire CSV into staging_products using COPY,
    then performs a single upsert to products.
    """
    db = SessionLocal()
    try:
        job = db.get(ImportJob, job_id)
        if not job:
            return {"status": "job-not-found"}

        job.status = JobStatus.parsing
        job.phase = "parsing"
        db.add(job); db.commit()

        # best-effort row count
        try:
            with open(upload_path, 'r', encoding='utf-8') as fh:
                total = sum(1 for _ in fh) - 1
        except Exception:
            total = None

        job.total_rows = total
        job.processed_rows = 0
        job.status = JobStatus.validating
        job.phase = "validating"
        db.add(job); db.commit()

        publish_job_event(job.id, {
            "id": job.id, "status": job.status.value if hasattr(job.status, "value") else str(job.status),
            "phase": job.phase, "total_rows": job.total_rows, "processed_rows": job.processed_rows
        })

        job.status = JobStatus.importing
        job.phase = "importing"
        db.add(job); db.commit()

        publish_job_event(job.id, {
            "id": job.id, "status": "importing", "phase": "starting_upsert",
            "total_rows": job.total_rows, "processed_rows": job.processed_rows
        })

        stats = _do_copy_and_upsert(job, upload_path)

        # finalize
        job.processed_rows = job.total_rows if job.total_rows is not None else (stats.get("inserted", 0) + stats.get("updated", 0))
        job.status = JobStatus.complete
        job.phase = "complete"
        db.add(job); db.commit()

        # --- start auto-notify webhooks snippet ---
        # enqueue webhook deliveries for subscribers of import.complete
        try:
            from backend.app.models.webhook import Webhook
            from backend.app.workers.webhook_tasks import deliver_webhook_task
            # small payload for webhook consumers
            payload = {"job_id": job.id, "total_rows": job.total_rows, "processed_rows": job.processed_rows}
            # query for active subscribers that include import.complete
            subs = db.query(Webhook).filter(Webhook.active == True).filter(Webhook.events.contains(["import.complete"])).all()
            for wh in subs:
                deliver_webhook_task.delay(wh.id, "import.complete", payload, 1)
        except Exception as _e:
            # log and continue - do not fail import on webhook errors
            print("webhook notify error:", _e)
        # --- end auto-notify webhooks snippet ---

        publish_job_event(job.id, {
            "id": job.id, "status": "complete", "phase": "complete",
            "total_rows": job.total_rows, "processed_rows": job.processed_rows,
            "inserted": stats.get("inserted", 0), "updated": stats.get("updated", 0)
        })
        return {"status": "ok", "stats": stats}

    except Exception as exc:
        # mark job failed
        try:
            job = db.get(ImportJob, job_id)
            if job:
                job.status = JobStatus.failed
                job.phase = "failed"
                job.error = f"{type(exc).__name__}: {str(exc)}"
                db.add(job); db.commit()
                publish_job_event(job.id, {
                    "id": job.id, "status": "failed", "phase": "failed", "error": job.error
                })
        except Exception:
            pass
        raise
    finally:
        db.close()

