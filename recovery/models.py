from dataclasses import dataclass
from typing import Optional

@dataclass
class RecoveredFile:
    path: str
    filename: str
    extension: str
    size_bytes: int
    sha256: Optional[str] = None
    hash_error: Optional[str] = None

@dataclass
class RecoveryMatch:
    recovered: RecoveredFile
    file_id: Optional[int]
    db_filename: Optional[str]
    db_path: Optional[str]
    method: str
    confidence: float
    status: str
    notes: str = ""
    approval_status: str = "PENDING"
    history_id: Optional[int] = None
