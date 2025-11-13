from datetime import datetime
from typing import Optional
import enum
import uuid

from sqlalchemy import String, Text, Integer, Enum, func
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base

class JobStatus(str, enum.Enum):
    queued = "queued"
    parsing = "parsing"
    validating = "validating"
    importing = "importing"
    complete = "complete"
    failed = "failed"

class ImportJob(Base):
    __tablename__ = "import_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus), nullable=False, default=JobStatus.queued)
    total_rows: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    processed_rows: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    phase: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    started_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    finished_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
