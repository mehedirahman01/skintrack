"""Submit and collect asynchronous photo scoring batches."""

import json
from uuid import uuid4

import anthropic

from skintrack.analysis import AnalysisResult, PROMPT_VERSION, parse_photo_response, photo_request
from skintrack.transactions import transaction

BATCH_SIZE = 25


def collect_batch(connection, batches, batch_key, remote_id, photo_ids, model, prompt_version):
    if batches.retrieve(remote_id).processing_status != "ended":
        print(f"Batch {remote_id} is still processing")
        return False

    remaining = set(photo_ids)
    with transaction(connection) as cursor:
        for item in batches.results(remote_id):
            if item.custom_id not in remaining:
                raise ValueError(f"Unexpected or repeated result ID in batch {remote_id}")
            remaining.remove(item.custom_id)
            outcome = item.result
            if outcome.type == "succeeded":
                result = parse_photo_response(outcome.message, model, prompt_version, batch=True)
            else:
                detail = getattr(getattr(outcome, "error", None), "error", None)
                error_type = getattr(detail, "type", None)
                error = f"Batch request {outcome.type}" + (f" ({error_type})" if error_type else "")
                result = AnalysisResult(model, prompt_version, None, False, error, 0, 0, 0)
            cursor.execute(
                """
                INSERT INTO raw.photo_analyses
                    (batch_key, photo_id, prompt_version, model, response, is_valid, error,
                     input_tokens, output_tokens, cost_usd)
                VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s)
                ON CONFLICT (batch_key, photo_id) WHERE batch_key IS NOT NULL DO NOTHING
                """,
                (batch_key, item.custom_id, result.prompt_version, result.model,
                 json.dumps(result.response) if result.response is not None else None,
                 result.is_valid, result.error, result.input_tokens, result.output_tokens,
                 result.cost_usd),
            )
        if remaining:
            raise ValueError(f"Batch {remote_id} did not return every requested photo")
        cursor.execute(
            "UPDATE pipeline.photo_batches SET state = 'imported', imported_at = now() WHERE batch_key = %s",
            (batch_key,),
        )
    print(f"Imported {len(photo_ids)} results from {remote_id}")
    return True


def run_photo_batches(connection, client, read_photo, model):
    batches = client.messages.batches
    with transaction(connection) as cursor:
        cursor.execute("""
            SELECT batch_key::text, remote_id, photo_ids::text[], model, prompt_version
            FROM pipeline.photo_batches
            WHERE state = 'submitted'
            ORDER BY created_at
        """)
        active = cursor.fetchall()
    pending = False
    for row in active:
        if not collect_batch(connection, batches, *row):
            pending = True
    if pending:
        return

    with transaction(connection) as cursor:
        # Keep selection and reservation together even if invoked outside Airflow.
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext('skintrack.photo_batches')::bigint)")
        cursor.execute("""
            SELECT batch_key, state FROM pipeline.photo_batches
            WHERE state IN ('submitting', 'submitted')
            ORDER BY created_at LIMIT 1
        """)
        reservation = cursor.fetchone()
        if reservation:
            if reservation[1] == "submitting":
                raise RuntimeError(f"Batch {reservation[0]} needs submission reconciliation")
            return

        cursor.execute(
            """
            SELECT p.photo_id::text, p.object_key FROM raw.photos AS p
            WHERE NOT EXISTS (
                SELECT 1 FROM raw.photo_analyses AS a
                WHERE a.photo_id = p.photo_id AND a.model = %s
                  AND a.prompt_version = %s AND a.is_valid
            )
            ORDER BY p.taken_on, p.photo_id
            LIMIT %s
            """,
            (model, PROMPT_VERSION, BATCH_SIZE),
        )
        photos = cursor.fetchall()
        if not photos:
            print("No photos need batch analysis")
            return
        requests = [
            {"custom_id": photo_id, "params": photo_request(read_photo(object_key), model)}
            for photo_id, object_key in photos
        ]
        batch_key = str(uuid4())
        cursor.execute(
            """
            INSERT INTO pipeline.photo_batches (batch_key, photo_ids, model, prompt_version, state)
            VALUES (%s, %s::uuid[], %s, %s, 'submitting')
            """,
            (batch_key, [photo_id for photo_id, _ in photos], model, PROMPT_VERSION),
        )

    try:
        # Request creation is deliberately not retried by the SDK.
        remote = batches.create(requests=requests)
    except anthropic.APIStatusError as exc:
        if exc.status_code in {400, 401, 403, 413, 422}:
            with transaction(connection) as cursor:
                cursor.execute(
                    "UPDATE pipeline.photo_batches SET state = 'rejected' WHERE batch_key = %s",
                    (batch_key,),
                )
        raise
    print(f"Batch reservation {batch_key} accepted as {remote.id}", flush=True)
    with transaction(connection) as cursor:
        cursor.execute(
            "UPDATE pipeline.photo_batches SET remote_id = %s, state = 'submitted' WHERE batch_key = %s",
            (remote.id, batch_key),
        )
