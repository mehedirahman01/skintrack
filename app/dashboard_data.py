"""Queries and local inbox writes for the dashboard."""

import hashlib
import io
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image, UnidentifiedImageError
from pillow_heif import register_heif_opener
from psycopg.types.json import Jsonb

register_heif_opener()

PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic", ".heif"}


def save_photo(inbox: Path, name: str, data: bytes, angle: str) -> bool:
    suffix = Path(name).suffix.lower()
    if suffix not in PHOTO_EXTENSIONS or not 0 < len(data) <= 20 * 1024 * 1024:
        raise ValueError("Choose a supported image under 20 MB.")
    if angle not in {"front", "left", "right"}:
        raise ValueError("Choose front, left, or right.")
    try:
        with Image.open(io.BytesIO(data)) as image:
            expected_format = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".heic": "HEIF", ".heif": "HEIF"}
            if image.format != expected_format[suffix]:
                raise ValueError("The image format does not match the file extension.")
            image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("That image could not be opened.") from exc
    inbox.mkdir(parents=True, exist_ok=True)
    fingerprint = hashlib.sha256(data).hexdigest()
    if any(inbox.glob(f"{fingerprint}_*")):
        return False

    destination = inbox / f"{fingerprint}_{angle}{suffix}"
    with NamedTemporaryFile(dir=inbox, suffix=".part", delete=False) as pending:
        temporary_path = Path(pending.name)
        try:
            pending.write(data)
            pending.close()
            temporary_path.chmod(0o644)  # Airflow runs as a separate user in Docker.
            os.replace(temporary_path, destination)
        finally:
            temporary_path.unlink(missing_ok=True)
    return True


def latest_snapshot(connection):
    return connection.execute("""
        SELECT snapshot.observed_on, snapshot.visible_concerns, snapshot.recent_changes,
               snapshot.product_associations, snapshot.ingredient_candidates, generated.summary
        FROM marts.skin_summary AS snapshot
        LEFT JOIN LATERAL (
            SELECT summary
            FROM marts.generated_skin_summaries
            WHERE observed_on = snapshot.observed_on AND summary IS NOT NULL
            ORDER BY generated_at DESC
            LIMIT 1
        ) AS generated ON true
    """).fetchone()


def read_routine(connection, log_date):
    return connection.execute("""
        SELECT logs.time_of_day, products.brand, products.name
        FROM raw.routine_logs AS logs
        JOIN raw.products AS products USING (product_id)
        WHERE logs.log_date = %s
        ORDER BY logs.time_of_day, products.name, products.brand
    """, (log_date,)).fetchall()


def read_warnings(connection):
    return connection.execute("""
        SELECT product_name, label_term, warning_type, note, evidence_url
        FROM marts.product_warnings
        ORDER BY product_name, label_term, warning_type
    """).fetchall()


def read_conflicts(connection, log_date):
    return connection.execute("""
        SELECT time_of_day, first_product_name, second_product_name, note, source_url
        FROM marts.routine_conflicts
        WHERE log_date = %s
        ORDER BY time_of_day, first_product_name, second_product_name
    """, (log_date,)).fetchall()


def read_profile(connection):
    # Show new corrections immediately while dbt prepares the next history version.
    rows = connection.execute("""
        WITH candidates AS (
            SELECT trait, value, trait_source, valid_from, 0 AS event_id
            FROM marts.skin_profile_history
            WHERE valid_from <= now() AND (valid_to IS NULL OR valid_to > now())
            UNION ALL
            SELECT trait.key, trait.value, 'user_stated', events.created_at, events.event_id
            FROM raw.skin_profile_events AS events
            CROSS JOIN LATERAL jsonb_each(
                CASE WHEN jsonb_typeof(events.profile) = 'object'
                     THEN events.profile ELSE '{}'::jsonb END
            ) AS trait
            WHERE events.source = 'user' AND events.created_at <= now()
        )
        SELECT DISTINCT ON (trait) trait, value, trait_source
        FROM candidates
        ORDER BY trait, (trait_source = 'user_stated') DESC, valid_from DESC, event_id DESC
    """).fetchall()
    return {trait: (value, source) for trait, value, source in rows}


def save_profile(connection, changes):
    connection.execute(
        "INSERT INTO raw.skin_profile_events (source, profile) VALUES ('user', %s)",
        (Jsonb(changes),),
    )
