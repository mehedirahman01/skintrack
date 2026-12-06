"""Shared database writes for the routine CLI and dashboard."""

import re


def add_product(connection, brand, name, barcode=None):
    if barcode and not re.fullmatch(r"[0-9]+", barcode):
        raise ValueError("A barcode must contain only digits")
    # Require a brand so the existing (name, brand) constraint makes retries safe.
    connection.execute(
        """
        INSERT INTO raw.products (brand, name, barcode)
        VALUES (%s, %s, %s)
        ON CONFLICT (name, brand) DO NOTHING
        """,
        (brand, name, barcode),
    )
    product_id, saved_barcode = connection.execute(
        "SELECT product_id, barcode FROM raw.products WHERE name = %s AND brand = %s",
        (name, brand),
    ).fetchone()
    if barcode and saved_barcode != barcode:
        raise ValueError(f"Product {product_id} already exists with a different or missing barcode")
    return product_id, saved_barcode


def log_routine(connection, log_date, session, product_ids):
    products = list(dict.fromkeys(product_ids))
    inserted = connection.execute(
        """
        INSERT INTO raw.routine_logs (log_date, time_of_day, product_id)
        SELECT %s, %s, product_id FROM unnest(%s::integer[]) AS ids(product_id)
        ON CONFLICT (log_date, time_of_day, product_id) DO NOTHING
        """,
        (log_date, session, products),
    )
    return f"{log_date} {session}: {inserted.rowcount} new entries, {len(products)} requested."

