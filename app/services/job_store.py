
import json
import os
import sqlite3
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "jobs.sqlite3"

DB_PATH = Path(os.getenv("JOB_DB_PATH", str(DEFAULT_DB_PATH))).expanduser().resolve()


class JobStore:
    """SQLite persistence for video job metadata and results."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.db_path,
            timeout=30,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS video_jobs (
                    video_id TEXT PRIMARY KEY,
                    language TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    result_json TEXT,
                    error TEXT
                )
                """
            )

    def save_job(self, job: Any) -> None:
        result_json = (
            json.dumps(job.result, ensure_ascii=False)
            if job.result is not None
            else None
        )

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO video_jobs (
                    video_id,
                    language,
                    status,
                    created_at,
                    updated_at,
                    result_json,
                    error
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(video_id) DO UPDATE SET
                    language = excluded.language,
                    status = excluded.status,
                    updated_at = excluded.updated_at,
                    result_json = excluded.result_json,
                    error = excluded.error
                """,
                (
                    job.video_id,
                    job.language,
                    job.status,
                    job.created_at,
                    job.updated_at,
                    result_json,
                    job.error,
                ),
            )

    def get_job(self, video_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM video_jobs WHERE video_id = ?",
                (video_id,),
            ).fetchone()

        if row is None:
            return None

        result = dict(row)
        result["result"] = (
            json.loads(result.pop("result_json"))
            if result["result_json"] is not None
            else None
        )
        return result

    def get_all_jobs(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM video_jobs ORDER BY created_at"
            ).fetchall()

        jobs = []
        for row in rows:
            item = dict(row)
            item["result"] = (
                json.loads(item.pop("result_json"))
                if item["result_json"] is not None
                else None
            )
            jobs.append(item)

        return jobs


job_store = JobStore()
