from pydantic import BaseModel
from typing import Optional

class ImportJobOut(BaseModel):
    id: str
    filename: str
    status: str
    phase: Optional[str] = None
    total_rows: Optional[int] = None
    processed_rows: Optional[int] = None
    error: Optional[str] = None

    class Config:
        from_attributes = True
