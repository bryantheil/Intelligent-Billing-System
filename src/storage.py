from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

_DB_PATH = Path("artifacts") / "jobs" / "jobs.db"
_INIT_LOCK = threading.Lock()
_INITIALIZED = False


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_storage() -> None:
    global _INITIALIZED
    if _INITIALIZED:
        return
    with _INIT_LOCK:
        if _INITIALIZED:
            return
        _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        with _connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    cancel_requested INTEGER NOT NULL DEFAULT 0,
                    message TEXT,
                    total INTEGER NOT NULL,
                    completed INTEGER NOT NULL,
                    failed INTEGER NOT NULL,
                    params_json TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    completed_at TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS job_items (
                    job_id TEXT NOT NULL,
                    item_index INTEGER NOT NULL,
                    filename TEXT NOT NULL,
                    document_id TEXT,
                    status TEXT NOT NULL,
                    needs_review INTEGER,
                    result_json_path TEXT,
                    PRIMARY KEY (job_id, item_index),
                    FOREIGN KEY(job_id) REFERENCES jobs(job_id)
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_jobs_created_at ON jobs(created_at DESC)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_job_items_job_id ON job_items(job_id, item_index)"
            )
            _ensure_jobs_column(
                conn,
                column_name="cancel_requested",
                column_def="INTEGER NOT NULL DEFAULT 0",
            )
            _ensure_jobs_column(
                conn,
                column_name="message",
                column_def="TEXT",
            )
            _ensure_jobs_column(
                conn,
                column_name="completed_at",
                column_def="TEXT",
            )
            conn.commit()
        _INITIALIZED = True


def _ensure_jobs_column(conn: sqlite3.Connection, column_name: str, column_def: str) -> None:
    existing = {
        str(row["name"])
        for row in conn.execute("PRAGMA table_info(jobs)").fetchall()
    }
    if column_name in existing:
        return
    conn.execute(f"ALTER TABLE jobs ADD COLUMN {column_name} {column_def}")


def create_job(
    job_id: str,
    created_at: str,
    total: int,
    params: dict[str, Any],
    file_entries: list[dict[str, Any]],
) -> None:
    init_storage()
    params_json = json.dumps(params, ensure_ascii=True)
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO jobs (
                job_id,
                created_at,
                status,
                cancel_requested,
                message,
                total,
                completed,
                failed,
                params_json
            )
            VALUES (?, ?, 'queued', 0, '', ?, 0, 0, ?)
            """,
            (job_id, created_at, total, params_json),
        )
        for entry in file_entries:
            conn.execute(
                """
                INSERT INTO job_items (job_id, item_index, filename, document_id, status, needs_review, result_json_path)
                VALUES (?, ?, ?, '', 'queued', NULL, '')
                """,
                (job_id, int(entry.get("item_index", 0)), str(entry.get("filename", "uploaded_file"))),
            )
        conn.commit()


def update_job_status(
    job_id: str,
    status: str,
    started_at: str | None = None,
    finished_at: str | None = None,
    message: str | None = None,
) -> None:
    init_storage()
    updates = ["status = ?"]
    values: list[Any] = [status]
    if started_at is not None:
        updates.append("started_at = ?")
        values.append(started_at)
    if finished_at is not None:
        updates.append("finished_at = ?")
        values.append(finished_at)
        updates.append("completed_at = ?")
        values.append(finished_at)
    if message is not None:
        updates.append("message = ?")
        values.append(message)
    values.append(job_id)
    with _connect() as conn:
        conn.execute(f"UPDATE jobs SET {', '.join(updates)} WHERE job_id = ?", values)
        conn.commit()


def is_job_cancel_requested(job_id: str) -> bool:
    init_storage()
    with _connect() as conn:
        row = conn.execute(
            "SELECT cancel_requested FROM jobs WHERE job_id = ?",
            (job_id,),
        ).fetchone()
    if not row:
        return False
    return bool(row["cancel_requested"])


def request_job_cancel(job_id: str) -> str:
    init_storage()
    with _connect() as conn:
        row = conn.execute(
            "SELECT status FROM jobs WHERE job_id = ?",
            (job_id,),
        ).fetchone()
        if not row:
            return "not_found"
        status = str(row["status"] or "")
        if status in {"completed", "failed", "cancelled"}:
            return "already_finished"
        conn.execute(
            """
            UPDATE jobs
            SET cancel_requested = 1,
                message = ?,
                status = CASE
                    WHEN status IN ('queued', 'running', 'cancelling') THEN 'cancelling'
                    ELSE status
                END
            WHERE job_id = ?
            """,
            ("Cancelled by user", job_id),
        )
        conn.commit()
    return "cancel_requested"


def cancel_pending_job_items(job_id: str) -> None:
    init_storage()
    with _connect() as conn:
        conn.execute(
            """
            UPDATE job_items
            SET status = 'cancelled'
            WHERE job_id = ?
              AND status IN ('queued', 'running')
            """,
            (job_id,),
        )
        conn.commit()


def update_job_counts(job_id: str, completed: int, failed: int) -> None:
    init_storage()
    with _connect() as conn:
        conn.execute(
            "UPDATE jobs SET completed = ?, failed = ? WHERE job_id = ?",
            (int(completed), int(failed), job_id),
        )
        conn.commit()


def update_job_item(
    job_id: str,
    item_index: int,
    document_id: str,
    status: str,
    needs_review: bool | None,
    result_json_path: str,
) -> None:
    init_storage()
    needs_review_db = None if needs_review is None else int(bool(needs_review))
    with _connect() as conn:
        conn.execute(
            """
            UPDATE job_items
            SET document_id = ?, status = ?, needs_review = ?, result_json_path = ?
            WHERE job_id = ? AND item_index = ?
            """,
            (
                document_id,
                status,
                needs_review_db,
                result_json_path,
                job_id,
                int(item_index),
            ),
        )
        conn.commit()


def fetch_job(job_id: str) -> dict[str, Any] | None:
    init_storage()
    with _connect() as conn:
        job_row = conn.execute(
            "SELECT * FROM jobs WHERE job_id = ?",
            (job_id,),
        ).fetchone()
        if not job_row:
            return None
        item_rows = conn.execute(
            "SELECT * FROM job_items WHERE job_id = ? ORDER BY item_index ASC",
            (job_id,),
        ).fetchall()
    return {
        "job": dict(job_row),
        "items": [dict(row) for row in item_rows],
    }


def fetch_recent_jobs(limit: int = 50) -> list[dict[str, Any]]:
    init_storage()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
    return [dict(row) for row in rows]
