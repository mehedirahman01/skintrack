"""Nightly photo ingestion, batch scoring, dbt and dashboard summary."""

import hashlib
import os
import shutil
import subprocess
import uuid
from contextlib import closing
from datetime import datetime
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo
from pathlib import Path

from airflow.providers.amazon.aws.hooks.s3 import S3Hook
from airflow.providers.postgres.hooks.postgres import PostgresHook
from airflow.sdk import dag, task

INBOX = Path("/opt/airflow/inbox")
PHOTO_TYPES = {".jpg", ".jpeg", ".png", ".heic", ".heif"}
BUCKET = os.environ.get("S3_BUCKET", "skintrack-raw")
MODEL = os.environ.get("SKIN_MODEL", "claude-opus-5-5")
SUMMARY_MODEL = os.environ.get("SKIN_SUMMARY_MODEL", "claude-sonnet-5-5")
BERLIN = ZoneInfo("Europe/Berlin")
DBT_PROJECT = Path("/opt/airflow/skintrack-dbt")


def ai_enabled():
    return os.environ.get("SKINTRACK_ENABLE_AI", "false").strip().lower() == "true"
S3_CONN_ID = "raw_storage"
DB_CONN_ID = "skintrack_db"
# Fixed namespace so the same file always gets the same photo_id.
PHOTO_NAMESPACE = uuid.UUID("5f1c7a52-3d1e-4c0b-9a57-2b8f4a9e6c11")


def _angle_from_name(name: str) -> str:
    name = name.lower()
    return "left" if "left" in name else "right" if "right" in name else "front"


@dag(
    schedule="15 3 * * *",
    start_date=datetime(2026, 12, 1, tzinfo=BERLIN),
    catchup=False,
    max_active_runs=1,          # never two runs at once (they'd analyse the same photos)
    is_paused_upon_creation=True,  # starts switched off: it spends money, so you switch it on
    tags=["nightly"],
)
def analyze_photos():
    @task
    def find_new_photos() -> list[dict]:
        db = PostgresHook(postgres_conn_id=DB_CONN_ID)
        known = {row[0] for row in db.get_records("SELECT sha256 FROM raw.photos WHERE sha256 IS NOT NULL")}
        new = []
        for path in sorted(INBOX.iterdir()):
            if path.suffix.lower() not in PHOTO_TYPES:
                continue
            sha = hashlib.sha256(path.read_bytes()).hexdigest()  # the file's fingerprint
            if sha not in known:
                new.append({"path": str(path), "sha256": sha})
        print(f"{len(new)} new photo(s) in the inbox")
        return new

    @task
    def store_photos(new_photos: list[dict]) -> int:
        from skintrack.photo_checks import load_and_prepare, taken_on

        s3 = S3Hook(aws_conn_id=S3_CONN_ID)
        db = PostgresHook(postgres_conn_id=DB_CONN_ID)
        stored = 0
        for p in new_photos:
            path = Path(p["path"])
            jpeg, check = load_and_prepare(str(path))
            if not check.ok:
                # Not stored, so it's checked again next run (in case the thresholds change).
                print(f"SKIPPED {path.name}: {'; '.join(check.problems)}")
                continue
            photo_id = str(uuid.uuid5(PHOTO_NAMESPACE, p["sha256"]))
            day = taken_on(str(path)) or datetime.now(BERLIN).date()
            key = f"photos/date={day.isoformat()}/{photo_id}.jpg"
            s3.load_bytes(jpeg, key=key, bucket_name=BUCKET, replace=True)
            db.run(
                """
                INSERT INTO raw.photos (photo_id, taken_on, angle, object_key, file_bytes, sha256, original_filename)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (photo_id) DO NOTHING
                """,
                parameters=(photo_id, day, _angle_from_name(path.name), key, len(jpeg), p["sha256"], path.name),
            )
            stored += 1
            print(f"stored {path.name} -> {key}")
        return stored

    @task
    def score_photo_batches() -> None:
        if not ai_enabled():
            print("Paid photo analysis is disabled")
            return

        import anthropic

        from skintrack.nightly_batches import run_photo_batches

        s3 = S3Hook(aws_conn_id=S3_CONN_ID)

        def read_photo(key):
            response = s3.get_key(key, bucket_name=BUCKET).get()
            with closing(response["Body"]) as body:
                return body.read()

        with closing(PostgresHook(postgres_conn_id=DB_CONN_ID).get_conn()) as connection:
            run_photo_batches(connection, anthropic.Anthropic(max_retries=0), read_photo, MODEL)

    @task
    def build_warehouse() -> None:
        with TemporaryDirectory(prefix="skintrack-dbt-") as directory:
            scratch = Path(directory)
            shutil.copyfile(DBT_PROJECT / "profiles.yml", scratch / "profiles.yml")
            subprocess.run(
                [
                    "/home/airflow/dbt-venv/bin/dbt", "--no-send-anonymous-usage-stats",
                    "--log-path", str(scratch / "logs"), "build",
                    "--project-dir", str(DBT_PROJECT), "--profiles-dir", directory,
                    "--target-path", str(scratch / "target"),
                ],
                check=True,
                timeout=900,
            )

    @task
    def write_summary() -> None:
        if not ai_enabled():
            print("Paid summary generation is disabled")
            return

        import anthropic

        from skintrack.nightly_summary import generate_summary

        with closing(PostgresHook(postgres_conn_id=DB_CONN_ID).get_conn()) as connection:
            generate_summary(connection, anthropic.Anthropic(max_retries=0), SUMMARY_MODEL)

    stored = store_photos(find_new_photos())
    stored >> score_photo_batches() >> build_warehouse() >> write_summary()


analyze_photos()
