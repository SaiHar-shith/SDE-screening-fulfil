# backend/app/workers/celery_app.py
from celery import Celery
import os

BROKER_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
BACKEND_URL = BROKER_URL

# Create the Celery app instance
app = Celery("sde_tasks", broker=BROKER_URL, backend=BACKEND_URL)

# Optional: task routes or config
app.conf.task_routes = {"backend.app.workers.tasks.*": {"queue": "celery"}}

# IMPORTANT: import the tasks module so the app knows about the tasks when the worker starts.
# This ensures tasks decorated with @app.task are registered.
# We import here rather than inside the tasks file to avoid circular imports at module-import time.
try:
    # relative import of the tasks module
    import backend.app.workers.tasks  # noqa: F401
except Exception as e:
    # Log import issues to help debugging startup problems
    # Note: don't raise here so the Celery worker can start; we'll see errors in logs if any.
    print("Warning: could not import backend.app.workers.tasks:", e)
