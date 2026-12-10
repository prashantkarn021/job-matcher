"""Job Repository: all the SQLite code lives here, and nowhere else.

SqliteJobRepository implements two small interfaces:
  JobWriter - used by the collector (save jobs)
  JobReader - used by the website (read jobs)
Each client only depends on the half it really needs (Interface Segregation).
"""
import json
import os
import sqlite3
from contextlib import contextmanager

import numpy as np

from core.interfaces import JobReader, JobWriter

DB_PATH = "data/jobs.db"
VECTOR_SIZE = 384

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    board TEXT NOT NULL,
    job_id INTEGER NOT NULL,
    company TEXT,
    title TEXT,
    location TEXT,
    location_status TEXT,
    url TEXT,
    description TEXT,
    skills TEXT,
    updated_at TEXT,
    last_checked TEXT,
    model_name TEXT,
    available INTEGER DEFAULT 1,
    PRIMARY KEY (board, job_id)
);
CREATE TABLE IF NOT EXISTS job_sections (
    board TEXT NOT NULL,
    job_id INTEGER NOT NULL,
    section_no INTEGER NOT NULL,
    text TEXT,
    vector BLOB,
    PRIMARY KEY (board, job_id, section_no),
    FOREIGN KEY (board, job_id) REFERENCES jobs (board, job_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS collection_log (
    board TEXT PRIMARY KEY,
    last_success TEXT
);
"""


def vector_to_blob(vector):
    return np.asarray(vector, dtype="float32").tobytes()


def blob_to_vector(blob):
    return np.frombuffer(blob, dtype="float32")


class SqliteJobRepository(JobReader, JobWriter):
    def __init__(self, db_path=DB_PATH):
        self._db_path = db_path
        self._shared = None
        if db_path != ":memory:":
            folder = os.path.dirname(db_path)
            if folder:
                os.makedirs(folder, exist_ok=True)
        conn = self._open()
        conn.executescript(SCHEMA)          # creates the tables the first time
        if db_path == ":memory:":
            self._shared = conn             # an in-memory database only lives in ONE connection
        else:
            conn.close()

    def _open(self):
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    @contextmanager
    def _session(self):
        """A short-lived connection (a new one per call, so Flask threads never share one)."""
        conn = self._shared if self._shared is not None else self._open()
        try:
            yield conn
        finally:
            if self._shared is None:
                conn.close()

    def close(self):
        if self._shared is not None:
            self._shared.close()
            self._shared = None

    # ---------- JobWriter ----------
    def get_existing(self, board):
        """{job_id: updated_at} for jobs already stored for this board."""
        with self._session() as conn:
            rows = conn.execute("SELECT job_id, updated_at FROM jobs WHERE board = ?", (board,))
            return {row["job_id"]: row["updated_at"] for row in rows}

    def save_board(self, board, prepared, unchanged_ids, checked_at, model_name):
        """Save one board's results in a single transaction: all of it, or none of it."""
        with self._session() as conn:
            with conn:   # commits at the end, rolls back if anything raises
                for job in prepared:
                    self._upsert_job(conn, board, job, checked_at, model_name)
                    conn.execute(
                        "DELETE FROM job_sections WHERE board = ? AND job_id = ?",
                        (board, job["job_id"]),
                    )
                    for number, (text, vector) in enumerate(job["sections"]):
                        conn.execute(
                            "INSERT INTO job_sections (board, job_id, section_no, text, vector) "
                            "VALUES (?, ?, ?, ?, ?)",
                            (board, job["job_id"], number, text, vector_to_blob(vector)),
                        )

                # unchanged jobs keep their vectors; only the check time is refreshed
                for job_id in unchanged_ids:
                    conn.execute(
                        "UPDATE jobs SET last_checked = ?, available = 1 WHERE board = ? AND job_id = ?",
                        (checked_at, board, job_id),
                    )

                # jobs of this board we did not see this time are marked unavailable (not deleted)
                seen = [job["job_id"] for job in prepared] + list(unchanged_ids)
                marks = ",".join("?" * len(seen))
                conn.execute(
                    f"UPDATE jobs SET available = 0 WHERE board = ? AND job_id NOT IN ({marks})",
                    [board] + seen,
                )

                conn.execute(
                    "INSERT INTO collection_log (board, last_success) VALUES (?, ?) "
                    "ON CONFLICT (board) DO UPDATE SET last_success = excluded.last_success",
                    (board, checked_at),
                )

    @staticmethod
    def _upsert_job(conn, board, job, checked_at, model_name):
        conn.execute(
            """
            INSERT INTO jobs (board, job_id, company, title, location, location_status,
                              url, description, skills, updated_at, last_checked,
                              model_name, available)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            ON CONFLICT (board, job_id) DO UPDATE SET
                company = excluded.company, title = excluded.title,
                location = excluded.location, location_status = excluded.location_status,
                url = excluded.url, description = excluded.description,
                skills = excluded.skills, updated_at = excluded.updated_at,
                last_checked = excluded.last_checked, model_name = excluded.model_name,
                available = 1
            """,
            (board, job["job_id"], job["company"], job["title"], job["location"],
             job["location_status"], job["url"], job["description"],
             json.dumps(job["skills"]), job["updated_at"], checked_at, model_name),
        )

    def last_success_times(self):
        """{board: ISO time of its last successful collection}."""
        with self._session() as conn:
            rows = conn.execute("SELECT board, last_success FROM collection_log").fetchall()
            return {row["board"]: row["last_success"] for row in rows}

    # ---------- JobReader ----------
    def load_available_jobs(self):
        """All available jobs, each with its skills and a (sections x 384) matrix of vectors."""
        jobs = []
        with self._session() as conn:
            rows = conn.execute("SELECT * FROM jobs WHERE available = 1").fetchall()
            for row in rows:
                parts = conn.execute(
                    "SELECT vector FROM job_sections WHERE board = ? AND job_id = ? ORDER BY section_no",
                    (row["board"], row["job_id"]),
                ).fetchall()
                if parts:
                    vectors = np.vstack([blob_to_vector(p["vector"]) for p in parts])
                else:
                    vectors = np.zeros((0, VECTOR_SIZE), dtype="float32")
                job = dict(row)
                job["skills"] = json.loads(row["skills"] or "[]")
                job["vectors"] = vectors
                jobs.append(job)
        return jobs

    # ---------- extra (used by the command-line summary) ----------
    def count_available(self):
        with self._session() as conn:
            return conn.execute("SELECT COUNT(*) FROM jobs WHERE available = 1").fetchone()[0]
