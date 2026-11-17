import sqlite3
import os
from datetime import datetime, timezone


RECOVERY_BATCHES_SQL = """
CREATE TABLE IF NOT EXISTS RecoveryBatches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    old_storage_id TEXT NOT NULL,
    new_storage_id TEXT NOT NULL,
    recovery_root TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'REVIEW',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    applied_at TEXT,
    rolled_back_at TEXT,
    verification_status TEXT,
    notes TEXT
)
"""

RECOVERY_HISTORY_SQL = """
CREATE TABLE IF NOT EXISTS RecoveryMatchHistory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL,
    file_id INTEGER NOT NULL,
    recovered_path TEXT NOT NULL,
    recovered_filename TEXT NOT NULL,
    recovered_extension TEXT NOT NULL,
    recovered_size_bytes INTEGER NOT NULL,
    recovered_sha256 TEXT,
    original_file_name TEXT NOT NULL,
    original_extension TEXT NOT NULL,
    original_size_bytes INTEGER NOT NULL,
    original_storage_id TEXT NOT NULL,
    original_full_path TEXT NOT NULL,
    original_file_hash TEXT,
    proposed_file_name TEXT NOT NULL,
    proposed_extension TEXT NOT NULL,
    proposed_size_bytes INTEGER NOT NULL,
    proposed_storage_id TEXT NOT NULL,
    proposed_full_path TEXT NOT NULL,
    proposed_file_hash TEXT,
    match_method TEXT NOT NULL,
    confidence REAL NOT NULL,
    match_status TEXT NOT NULL,
    approval_status TEXT NOT NULL DEFAULT 'PENDING',
    rejection_reason TEXT,
    applied_at TEXT,
    rolled_back_at TEXT,
    FOREIGN KEY(batch_id) REFERENCES RecoveryBatches(id),
    FOREIGN KEY(file_id) REFERENCES Files(id)
)
"""

def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

class RecoveryDatabase:
    """Database access for recovery proposals and transactional reconciliation."""

    def __init__(self, db_path):
        self.db_path = db_path
        self.ensure_recovery_schema()

    def _connect(self):
        if not self.db_path:
            raise ValueError("No SQLite database is selected.")
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def ensure_recovery_schema(self):
        conn = self._connect()
        try:
            conn.execute(RECOVERY_BATCHES_SQL)
            conn.execute(RECOVERY_HISTORY_SQL)
            conn.commit()
        finally:
            conn.close()

    def get_storage_files(self, storage_id):
        conn = self._connect()
        try:
            rows = conn.execute("""
                SELECT id, file_name, extension, size_bytes,
                       storage_id, full_path, file_hash
                FROM Files
                WHERE storage_id = ?
                ORDER BY file_name COLLATE NOCASE
            """, (storage_id,)).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def get_storage_ids(self):
        conn = self._connect()
        try:
            rows = conn.execute("""
                SELECT DISTINCT storage_id FROM Files
                WHERE storage_id IS NOT NULL AND TRIM(storage_id) <> ''
                ORDER BY storage_id
            """).fetchall()
            return [r[0] for r in rows]
        finally:
            conn.close()

    def get_applied_recovery_paths(self, recovery_root=None):
        """Return recovered paths already applied and not rolled back.

        Applied paths are excluded from later scans of the same recovery
        location. Rolled-back batches are intentionally omitted so those files
        can be reviewed again.
        """
        conn = self._connect()
        try:
            rows = conn.execute("""
                SELECT proposed_full_path
                FROM RecoveryMatchHistory
                WHERE applied_at IS NOT NULL AND rolled_back_at IS NULL
            """).fetchall()
            paths = [row[0] for row in rows if row[0]]
            if not recovery_root:
                return paths
            root_key = os.path.normcase(os.path.abspath(os.path.normpath(recovery_root)))
            return [
                path for path in paths
                if os.path.normcase(os.path.abspath(os.path.normpath(path))) == root_key
                or os.path.normcase(os.path.abspath(os.path.normpath(path))).startswith(root_key + os.sep)
            ]
        finally:
            conn.close()

    def create_batch(self, old_storage_id, new_storage_id, recovery_root, matches):
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute("""INSERT INTO RecoveryBatches
                (old_storage_id, new_storage_id, recovery_root, status)
                VALUES (?, ?, ?, 'REVIEW')""",
                (old_storage_id, new_storage_id, recovery_root))
            batch_id = cur.lastrowid
            for match in matches:
                if match.file_id is None:
                    continue
                row = conn.execute("""SELECT file_name, extension, size_bytes,
                    storage_id, full_path, file_hash FROM Files WHERE id = ?""",
                    (match.file_id,)).fetchone()
                if row is None:
                    raise ValueError(f"Files record {match.file_id} no longer exists")
                recovered = match.recovered
                conn.execute("""INSERT INTO RecoveryMatchHistory (
                    batch_id, file_id, recovered_path, recovered_filename,
                    recovered_extension, recovered_size_bytes, recovered_sha256,
                    original_file_name, original_extension, original_size_bytes,
                    original_storage_id, original_full_path, original_file_hash,
                    proposed_file_name, proposed_extension, proposed_size_bytes,
                    proposed_storage_id, proposed_full_path, proposed_file_hash,
                    match_method, confidence, match_status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (batch_id, match.file_id, recovered.path, recovered.filename,
                    recovered.extension, recovered.size_bytes, recovered.sha256,
                    row["file_name"], row["extension"], row["size_bytes"],
                    row["storage_id"], row["full_path"], row["file_hash"],
                    os.path.splitext(recovered.filename)[0], recovered.extension,
                    recovered.size_bytes, new_storage_id, recovered.path,
                    recovered.sha256, match.method, match.confidence, match.status))
            conn.commit()
            return batch_id
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def set_match_approval(self, history_id, approved, reason=None):
        self.set_match_approvals([history_id], approved, reason)

    def set_match_approvals(self, history_ids, approved, reason=None):
        history_ids = list(dict.fromkeys(history_ids))
        if not history_ids:
            return
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            status = "APPROVED" if approved else "REJECTED"
            for history_id in history_ids:
                cur = conn.execute("""UPDATE RecoveryMatchHistory
                    SET approval_status = ?, rejection_reason = ?
                    WHERE id = ? AND applied_at IS NULL""", (status, reason, history_id))
                if cur.rowcount != 1:
                    raise ValueError(
                        f"Recovery match {history_id} was not found or is already applied"
                    )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_batch_matches(self, batch_id):
        conn = self._connect()
        try:
            return [dict(row) for row in conn.execute(
                "SELECT * FROM RecoveryMatchHistory WHERE batch_id = ? ORDER BY id", (batch_id,)
            ).fetchall()]
        finally:
            conn.close()

    def apply_batch(self, batch_id):
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            batch = conn.execute("SELECT * FROM RecoveryBatches WHERE id = ?", (batch_id,)).fetchone()
            if batch is None:
                raise ValueError("Recovery batch not found")
            rows = conn.execute("""SELECT * FROM RecoveryMatchHistory
                WHERE batch_id = ? AND approval_status = 'APPROVED' AND applied_at IS NULL""", (batch_id,)).fetchall()
            if not rows:
                raise ValueError("No approved, unapplied matches in this recovery batch")
            for row in rows:
                conflict = conn.execute("""SELECT id FROM Files
                    WHERE id <> ? AND file_name = ? AND size_bytes = ?""",
                    (row["file_id"], row["proposed_file_name"], row["proposed_size_bytes"])).fetchone()
                if conflict:
                    raise ValueError(f"Applying match {row['id']} conflicts with Files record {conflict[0]}")
                updated = conn.execute("""UPDATE Files SET file_name = ?, extension = ?,
                    size_bytes = ?, storage_id = ?, full_path = ?, file_hash = ? WHERE id = ?""",
                    (row["proposed_file_name"], row["proposed_extension"], row["proposed_size_bytes"],
                     row["proposed_storage_id"], row["proposed_full_path"], row["proposed_file_hash"], row["file_id"]))
                if updated.rowcount != 1:
                    raise ValueError(f"Files record {row['file_id']} no longer exists")
                conn.execute("UPDATE RecoveryMatchHistory SET applied_at = ? WHERE id = ?", (_now(), row["id"]))
            conn.execute("UPDATE RecoveryBatches SET status = 'APPLIED', applied_at = ? WHERE id = ?", (_now(), batch_id))
            conn.commit()
            return len(rows)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def rollback_batch(self, batch_id):
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute("SELECT * FROM RecoveryMatchHistory WHERE batch_id = ? AND applied_at IS NOT NULL AND rolled_back_at IS NULL", (batch_id,)).fetchall()
            if not rows:
                raise ValueError("Recovery batch has no applied matches to roll back")
            for row in rows:
                conn.execute("""UPDATE Files SET file_name = ?, extension = ?, size_bytes = ?,
                    storage_id = ?, full_path = ?, file_hash = ? WHERE id = ?""",
                    (row["original_file_name"], row["original_extension"], row["original_size_bytes"],
                     row["original_storage_id"], row["original_full_path"], row["original_file_hash"], row["file_id"]))
                conn.execute("UPDATE RecoveryMatchHistory SET rolled_back_at = ? WHERE id = ?", (_now(), row["id"]))
            conn.execute("UPDATE RecoveryBatches SET status = 'ROLLED_BACK', rolled_back_at = ? WHERE id = ?", (_now(), batch_id))
            conn.commit()
            return len(rows)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def verify_batch(self, batch_id):
        import hashlib
        rows = self.get_batch_matches(batch_id)
        verified = 0
        mismatches = []
        for row in rows:
            if not row["applied_at"] or row["rolled_back_at"]:
                continue
            path = row["proposed_full_path"]
            try:
                size = os.path.getsize(path)
                digest = None
                if row["proposed_file_hash"]:
                    with open(path, "rb") as stream:
                        digest = hashlib.sha256(stream.read()).hexdigest()
                conn = self._connect()
                try:
                    db_row = conn.execute("""SELECT file_name, extension, size_bytes,
                        storage_id, full_path, file_hash FROM Files WHERE id = ?""",
                        (row["file_id"],)).fetchone()
                finally:
                    conn.close()
                db_ok = bool(db_row) and (
                    db_row["file_name"] == row["proposed_file_name"] and
                    db_row["extension"] == row["proposed_extension"] and
                    db_row["size_bytes"] == row["proposed_size_bytes"] and
                    db_row["storage_id"] == row["proposed_storage_id"] and
                    db_row["full_path"] == path and
                    db_row["file_hash"] == row["proposed_file_hash"]
                )
                disk_ok = size == row["proposed_size_bytes"] and (
                    not row["proposed_file_hash"] or digest == row["proposed_file_hash"]
                )
                ok = db_ok and disk_ok
            except OSError as exc:
                ok = False
                size = None
                mismatches.append({"history_id": row["id"], "path": path, "error": str(exc)})
            if ok:
                verified += 1
            elif not any(x.get("history_id") == row["id"] for x in mismatches):
                mismatches.append({"history_id": row["id"], "path": path, "size": size,
                                   "expected_size": row["proposed_size_bytes"],
                                   "database_matches": db_ok})
        status = "VERIFIED" if not mismatches else "MISMATCH"
        conn = self._connect()
        try:
            conn.execute("UPDATE RecoveryBatches SET verification_status = ? WHERE id = ?", (status, batch_id))
            conn.commit()
        finally:
            conn.close()
        return {"batch_id": batch_id, "status": status, "verified": verified, "checked": len([r for r in rows if r["applied_at"] and not r["rolled_back_at"]]), "mismatches": mismatches}
