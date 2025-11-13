# process_job_sync.py
import os, sys, traceback
sys.path.insert(0, os.getcwd())

from backend.app.core.db import SessionLocal
from backend.app.models.import_job import ImportJob, JobStatus
from backend.app.models.product import Product
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
import csv

JOB_ID = "49553a47-bb07-4662-a9cd-5440a7028862"
UPLOAD_FILENAME = f"{JOB_ID}__sample.csv"
UPLOAD_PATH = os.path.join(os.getcwd(), "uploads", UPLOAD_FILENAME)

CHUNK_SIZE = 1000

def _process_chunk(db, batch, job):
    skus_lower = [s["sku"].lower() for s in batch]
    existing = db.query(Product).filter(func.lower(Product.sku).in_(skus_lower)).all()
    existing_map = {p.sku.lower(): p for p in existing}

    to_insert = []
    for item in batch:
        key = item["sku"].lower()
        if key in existing_map:
            p = existing_map[key]
            p.name = item["name"]
            p.description = item["description"]
            p.price = item["price"]
            db.add(p)
        else:
            newp = Product(
                sku=item["sku"],
                name=item["name"] or "Unnamed",
                description=item["description"] or None,
                price=item["price"] or 0.0,
            )
            to_insert.append(newp)

    if to_insert:
        try:
            db.bulk_save_objects(to_insert)
        except Exception:
            # fallback to row-by-row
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

    job.processed_rows = (job.processed_rows or 0) + len(batch)
    job.phase = "importing"
    job.status = JobStatus.importing
    db.add(job)
    db.commit()

def run_import_sync(job_id, upload_path):
    db = SessionLocal()
    try:
        job = db.get(ImportJob, job_id)
        if not job:
            print("ERROR: No job row found for id", job_id)
            return {"error": "job-not-found"}

        # mark parsing
        job.status = JobStatus.parsing
        job.phase = "parsing"
        db.add(job); db.commit()

        # count rows
        total = 0
        with open(upload_path, newline='', encoding='utf-8') as csvfile:
            reader = csv.reader(csvfile)
            total = sum(1 for _ in reader) - 1
        if total < 0:
            total = 0

        job.total_rows = total
        job.processed_rows = 0
        job.status = JobStatus.validating
        job.phase = "validating"
        db.add(job); db.commit()

        # process
        with open(upload_path, newline='', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)
            batch = []
            for row in reader:
                sku = (row.get("sku") or "").strip()
                if not sku:
                    job.error = (job.error or "") + f"Missing SKU near row {job.processed_rows + len(batch) + 2}\n"
                    db.add(job); db.commit()
                    continue
                name = (row.get("name") or "").strip()
                desc = (row.get("description") or "").strip()
                price_raw = (row.get("price") or "").strip() or "0"
                try:
                    price = float(price_raw)
                except:
                    price = 0.0
                batch.append({"sku": sku, "name": name, "description": desc, "price": price})

                if len(batch) >= CHUNK_SIZE:
                    _process_chunk(db, batch, job)
                    batch = []

            if batch:
                _process_chunk(db, batch, job)

        job.status = JobStatus.complete
        job.phase = "complete"
        db.add(job); db.commit()
        return {"status": "ok"}

    except Exception as exc:
        print("Exception during import:", exc)
        traceback.print_exc()
        try:
            job = db.get(ImportJob, job_id)
            if job:
                job.status = JobStatus.failed
                job.phase = "failed"
                job.error = f"{type(exc).__name__}: {str(exc)}"
                db.add(job); db.commit()
        except Exception:
            pass
        return {"error": "exception", "detail": str(exc)}
    finally:
        db.close()

if __name__ == "__main__":
    print("Python:", sys.executable)
    print("Upload:", UPLOAD_PATH)
    if not os.path.exists(UPLOAD_PATH):
        print("ERROR: upload file not found:", UPLOAD_PATH)
        sys.exit(2)
    res = run_import_sync(JOB_ID, UPLOAD_PATH)
    print("Result:", res)

    # print job row
    db = SessionLocal()
    job = db.get(ImportJob, JOB_ID)
    if job:
        print("Job row after run -> status:", job.status, "phase:", job.phase, "processed_rows:", job.processed_rows, "total_rows:", job.total_rows, "error:", job.error)
    db.close()
