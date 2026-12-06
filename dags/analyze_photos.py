"""Day 2: find new selfies, store them, and analyse them with Claude.

Drop selfies into data/photos/ on your Mac (the pipeline sees them as /opt/airflow/inbox).
Each run:
  1. find_new_photos   - which inbox files haven't been stored yet? (by file fingerprint)
  2. store_photos      - check each one, save it in object storage, record it in raw.photos
  3. analyse_photos    - ask Claude about every stored photo without a valid analysis,
                         and save every answer (good or bad) in raw.photo_analyses

Safe to re-run: a photo is only stored once, and only analysed again if the prompt
version or model changes, or the last attempt failed.
"""

import hashlib
import json
import os
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from airflow.providers.amazon.aws.hooks.s3 import S3Hook
from airflow.providers.postgres.hooks.postgres import PostgresHook
from airflow.sdk import dag, task

INBOX = Path("/opt/airflow/inbox")
PHOTO_TYPES = {".jpg", ".jpeg", ".png", ".heic", ".heif"}
BUCKET = os.environ.get("S3_BUCKET", "skintrack-raw")
MODEL = os.environ.get("SKIN_MODEL", "claude-opus-5-5")
S3_CONN_ID = "raw_storage"
DB_CONN_ID = "skintrack_db"
# Fixed namespace so the same file always gets the same photo_id.
PHOTO_NAMESPACE = uuid.UUID("5f1c7a52-3d1e-4c0b-9a57-2b8f4a9e6c11")


def _angle_from_name(name: str) -> str:
    name = name.lower()
    return "left" if "left" in name else "right" if "right" in name else "front"


@dag(
    schedule="@daily",          # every night; you can also press Trigger any time
    start_date=datetime(2026, 12, 1),
    catchup=False,
    max_active_runs=1,          # never two runs at once (they'd analyse the same photos)
    is_paused_upon_creation=True,  # starts switched off: it spends money, so you switch it on
    tags=["day2"],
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
            day = taken_on(str(path)) or date.today()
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
    def analyse_photos(_stored: int) -> None:
        from skintrack.analysis import PROMPT_VERSION, analyze_photo

        s3 = S3Hook(aws_conn_id=S3_CONN_ID)
        db = PostgresHook(postgres_conn_id=DB_CONN_ID)
        todo = db.get_records(
            """
            SELECT p.photo_id, p.object_key
            FROM raw.photos p
            WHERE NOT EXISTS (
                SELECT 1 FROM raw.photo_analyses a
                WHERE a.photo_id = p.photo_id AND a.prompt_version = %s
                  AND a.model = %s AND a.is_valid
            )
            ORDER BY p.taken_on
            """,
            parameters=(PROMPT_VERSION, MODEL),
        )
        print(f"{len(todo)} photo(s) to analyse with {MODEL}, prompt {PROMPT_VERSION}")
        total = 0.0
        for photo_id, key in todo:
            jpeg = s3.get_key(key, bucket_name=BUCKET).get()["Body"].read()
            r = analyze_photo(jpeg, model=MODEL)
            total += r.cost_usd
            db.run(
                """
                INSERT INTO raw.photo_analyses
                    (photo_id, prompt_version, model, response, is_valid, error,
                     input_tokens, output_tokens, cost_usd, analysed_at)
                VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s)
                """,
                parameters=(photo_id, r.prompt_version, r.model,
                            json.dumps(r.response) if r.response else None, r.is_valid, r.error,
                            r.input_tokens, r.output_tokens, r.cost_usd, datetime.now(timezone.utc)),
            )
            print(f"{photo_id}: valid={r.is_valid} cost=${r.cost_usd:.4f} {r.error or ''}")
        print(f"total cost this run: ${total:.4f}")

    analyse_photos(store_photos(find_new_photos()))


analyze_photos()
