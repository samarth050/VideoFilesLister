import sqlite3
import os
from db.schema import (
    FILES_TABLE_SQL,
    FILES_TABLE_INDEX,
    CATEGORIES_TABLE_SQL,
    STORAGE_CAPACITY_TABLE_SQL,
    MOVIE_TABLE_SQL,
    DB_SELECT_ALL,
)

def init_db(db_path, fresh=False):
        """
        Initialize database.
        fresh=True → drops Files and Categories tables and recreates them (CLEAN RESET).
        """

        db_dir = os.path.dirname(os.path.abspath(db_path))
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)

        conn = sqlite3.connect(db_path)
        cur = conn.cursor()

        if fresh:
            cur.execute("DROP TABLE IF EXISTS MovieDetails")
            cur.execute("DROP TABLE IF EXISTS Files")
            cur.execute("DROP TABLE IF EXISTS Categories")
            cur.execute("DROP TABLE IF EXISTS StorageCapacity")

        cur.execute(FILES_TABLE_SQL)
        cur.execute(MOVIE_TABLE_SQL)
        cur.execute(FILES_TABLE_INDEX)
        cur.execute(CATEGORIES_TABLE_SQL)
        cur.execute(STORAGE_CAPACITY_TABLE_SQL)

        conn.commit()
        conn.close()

def ensure_global_unique_index(db_path):
    if not db_path:
        return

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    # Create unique index safely
    cur.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_file_global
        ON Files (file_name, size_bytes);
    """)

    conn.commit()
    conn.close()

def get_storage_ids(conn):
    cursor = conn.cursor()
    cursor.execute("""
        SELECT DISTINCT storage_id
        FROM files
        WHERE storage_id IS NOT NULL
        ORDER BY storage_id
    """)
    return [row[0] for row in cursor.fetchall()]
