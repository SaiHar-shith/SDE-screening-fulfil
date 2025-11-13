# SDE Screening Starter (Backend)

## Quickstart (Docker)
```bash
docker-compose up --build
# API at http://localhost:8000
# Health: http://localhost:8000/api/v1/health
```

## Local (without Docker)
- Start Postgres and Redis locally.
- Create `.env` with DATABASE_URL, REDIS_URL, SECRET_KEY (optional).
- Install deps and run:
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn backend.app.main:app --reload
```

## Endpoints now
- `GET /api/v1/health` – returns ok
- `POST /api/v1/products` – create product
- `GET /api/v1/products` – list products
- `PATCH /api/v1/products/{id}` – update product
- `DELETE /api/v1/products/{id}` – delete product

Next steps: add CSV import API + Celery tasks, progress tracking endpoints, bulk delete, and webhooks.
