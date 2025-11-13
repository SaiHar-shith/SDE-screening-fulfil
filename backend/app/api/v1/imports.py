# backend/app/api/v1/imports.py
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends, Request
from sqlalchemy.orm import Session
from backend.app.core.db import get_db
from backend.app.models.import_job import ImportJob, JobStatus
from backend.app.schemas.imports import ImportJobOut
from backend.app.workers.tasks import import_csv_task, copy_import_task

import uuid
import os
import json
import asyncio
from fastapi.responses import StreamingResponse

import redis.asyncio as aioredis

router = APIRouter()

UPLOAD_DIR = os.path.join(os.getcwd(), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
# threshold in bytes when to prefer copy automatically (matches worker's env default)
COPY_THRESHOLD_BYTES = int(os.getenv("COPY_THRESHOLD_BYTES", str(5 * 1024 * 1024)))

@router.post("/imports", response_model=ImportJobOut, status_code=201)
async def create_import(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db)):
    """
    Upload CSV and create an import job.
    Optional query param: ?use_copy=true to force COPY path.
    Otherwise automatic heuristic: if file size >= COPY_THRESHOLD_BYTES use COPY.
    """
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV files are accepted")

    job_id = str(uuid.uuid4())
    filename = f"{job_id}__{os.path.basename(file.filename)}"
    path = os.path.join(UPLOAD_DIR, filename)

    # save file
    with open(path, "wb") as f:
        contents = await file.read()
        f.write(contents)

    job = ImportJob(id=job_id, filename=filename, status=JobStatus.queued, total_rows=None, processed_rows=0, phase="queued")
    db.add(job)
    db.commit()
    db.refresh(job)

    # choose COPY vs chunk logic
    use_copy = False
    # 1) request-level override
    qparams = request.query_params
    if "use_copy" in qparams:
        v = qparams.get("use_copy", "").lower()
        if v in ("1", "true", "yes", "on"):
            use_copy = True

    # 2) automatic by file size if not overridden
    if not use_copy:
        try:
            size = os.path.getsize(path)
            if size >= COPY_THRESHOLD_BYTES:
                use_copy = True
        except Exception:
            pass

    # enqueue the appropriate task
    if use_copy:
        copy_import_task.delay(job_id, path)
    else:
        import_csv_task.delay(job_id, path)

    return job

@router.get("/imports/{job_id}", response_model=ImportJobOut)
def get_import(job_id: str, db: Session = Depends(get_db)):
    job = db.get(ImportJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/imports/{job_id}/events")
async def import_events(job_id: str, db: Session = Depends(get_db)):
    """
    SSE endpoint powered by Redis pub/sub.
    Sends initial DB snapshot, then subscribes to channel import:{job_id}.
    """
    async def event_generator():
        # initial snapshot
        job = db.get(ImportJob, job_id)
        if not job:
            payload = {"type": "not-found", "job_id": job_id}
            yield f"event: not-found\ndata: {json.dumps(payload)}\n\n"
            return

        init_payload = {
            "id": job.id,
            "status": job.status.value if hasattr(job.status, "value") else str(job.status),
            "phase": job.phase,
            "total_rows": job.total_rows,
            "processed_rows": job.processed_rows,
            "error": job.error,
        }
        yield f"data: {json.dumps(init_payload)}\n\n"

        # async redis subscribe & forward
        try:
            r = aioredis.from_url(REDIS_URL)
            pubsub = r.pubsub()
            channel = f"import:{job_id}"
            await pubsub.subscribe(channel)

            while True:
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg is None:
                    await asyncio.sleep(0.1)
                    continue
                data = msg.get("data")
                if isinstance(data, (bytes, bytearray)):
                    data = data.decode("utf-8")
                # forward as SSE
                yield f"data: {data}\n\n"
                # break if final
                try:
                    parsed = json.loads(data)
                    st = parsed.get("status")
                    if st in ("complete", "failed"):
                        break
                except Exception:
                    pass

            try:
                await pubsub.unsubscribe(channel)
            except Exception:
                pass
            await r.close()
        except Exception as exc:
            # Redis error: log and finish
            print("SSE redis error:", exc)
            return

    return StreamingResponse(event_generator(), media_type="text/event-stream")
