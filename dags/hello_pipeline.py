"""Day 1: prove Airflow can write to object storage and to Postgres.

Trigger it from the Airflow UI. It writes a small JSON file to the raw bucket,
records it in raw.pipeline_heartbeats, then reads both back to check them.
"""

import json
import os
from datetime import datetime, timezone

from airflow.providers.amazon.aws.hooks.s3 import S3Hook
from airflow.providers.postgres.hooks.postgres import PostgresHook
from airflow.sdk import dag, get_current_context, task

BUCKET = os.environ.get("S3_BUCKET", "skintrack-raw")
S3_CONN_ID = "raw_storage"
DB_CONN_ID = "skintrack_db"


@dag(
    schedule=None,
    start_date=datetime(2026, 12, 1),
    catchup=False,
    tags=["day1"],
)
def hello_pipeline():
    @task
    def write_to_storage() -> str:
        run_id = get_current_context()["run_id"]
        key = f"heartbeats/{run_id}.json"
        body = json.dumps({"run_id": run_id, "at": datetime.now(timezone.utc).isoformat()})
        S3Hook(aws_conn_id=S3_CONN_ID).load_string(body, key=key, bucket_name=BUCKET, replace=True)
        return key

    @task
    def record_in_postgres(key: str) -> str:
        run_id = get_current_context()["run_id"]
        # ON CONFLICT makes re-runs safe: the same run never creates two rows.
        PostgresHook(postgres_conn_id=DB_CONN_ID).run(
            """
            INSERT INTO raw.pipeline_heartbeats (run_id, object_key)
            VALUES (%s, %s)
            ON CONFLICT (run_id) DO UPDATE SET object_key = EXCLUDED.object_key
            """,
            parameters=(run_id, key),
        )
        return key

    @task
    def check_round_trip(key: str) -> None:
        if not S3Hook(aws_conn_id=S3_CONN_ID).check_for_key(key, bucket_name=BUCKET):
            raise ValueError(f"{key} is missing from bucket {BUCKET}")
        row = PostgresHook(postgres_conn_id=DB_CONN_ID).get_first(
            "SELECT count(*) FROM raw.pipeline_heartbeats WHERE object_key = %s", parameters=(key,)
        )
        if row[0] != 1:
            raise ValueError(f"Expected 1 heartbeat row for {key}, found {row[0]}")
        print(f"Round trip OK: {key} is in storage and in Postgres")

    check_round_trip(record_in_postgres(write_to_storage()))


hello_pipeline()
