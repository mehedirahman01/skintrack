"""Add products, log skincare use, and check saved ingredient lists."""

import argparse
import os
import re
from datetime import date
from pathlib import Path

import anthropic
import psycopg
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv

from ingredient_sources import save_fallback
from lookup_ingredients import connect_database, lookup_ingredients


def add_product(connection, args):
    if args.barcode and not re.fullmatch(r"[0-9]+", args.barcode):
        raise ValueError("A barcode must contain only digits")
    # Require a brand so the existing (name, brand) constraint makes retries safe.
    connection.execute(
        """
        INSERT INTO raw.products (brand, name, barcode)
        VALUES (%s, %s, %s)
        ON CONFLICT (name, brand) DO NOTHING
        """,
        (args.brand, args.name, args.barcode),
    )
    product_id, saved_barcode = connection.execute(
        "SELECT product_id, barcode FROM raw.products WHERE name = %s AND brand = %s",
        (args.name, args.brand),
    ).fetchone()
    if args.barcode and saved_barcode != args.barcode:
        raise ValueError(f"Product {product_id} already exists with a different or missing barcode")
    return product_id, saved_barcode


def log_routine(connection, args):
    products = list(dict.fromkeys(args.product_ids))
    inserted = connection.execute(
        """
        INSERT INTO raw.routine_logs (log_date, time_of_day, product_id)
        SELECT %s, %s, product_id FROM unnest(%s::integer[]) AS ids(product_id)
        ON CONFLICT (log_date, time_of_day, product_id) DO NOTHING
        """,
        (args.date, args.session, products),
    )
    return f"{args.date} {args.session}: {inserted.rowcount} new entries, {len(products)} requested."


def show_routine(connection, args):
    rows = connection.execute(
        """
        SELECT logs.time_of_day, products.product_id, products.brand, products.name
        FROM raw.routine_logs AS logs
        JOIN raw.products AS products USING (product_id)
        WHERE logs.log_date = %s
        ORDER BY logs.time_of_day, products.name, products.product_id
        """,
        (args.date,),
    )
    return "\n".join(f"{session} | {pid} | {brand or ''} {name}".strip() for session, pid, brand, name in rows) or "No products logged."


def check_product(connection, product_id, sensitivities):
    rows = connection.execute(
        """
        SELECT DISTINCT terms.label_term, terms.lookup_id, terms.source,
               terms.ingredient_name IN (
                   SELECT staging.ingredient_name(term) FROM unnest(%s::text[]) AS requested(term)
               ) AS sensitivity_match,
               evidence.source_url
        FROM staging.product_ingredient_terms AS terms
        LEFT JOIN staging.comedogenicity_evidence AS evidence
          ON evidence.ingredient_name = terms.ingredient_name
        WHERE product_id = %s AND lookup_id IS NOT NULL
        """,
        (sensitivities, product_id),
    ).fetchall()
    if not rows:
        return "No saved ingredient list to check."
    warnings = []
    for label, lookup_id, source, sensitivity_match, evidence_url in rows:
        if sensitivity_match:
            warnings.append(f"Reported sensitivity: {label} (lookup {lookup_id}, {source})")
        if evidence_url:
            warnings.append(
                f"Ingredient to review: {label} (lookup {lookup_id}, {source}). "
                f"Evidence is from ingredient testing in a rabbit-ear assay: {evidence_url}"
            )
    return "\n".join(sorted(warnings)) or "No matches in the current ingredient rules."


def nonblank(text):
    if not text.strip():
        raise argparse.ArgumentTypeError("Enter a nonblank value")
    return text.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser("add", help="add or reuse a product and check any available list")
    add.add_argument("brand", type=nonblank)
    add.add_argument("name", type=nonblank)
    add.add_argument("--barcode")
    add.add_argument("--sensitivity", action="append", default=[], type=nonblank)

    log = commands.add_parser("log", help="log one or more products in an AM or PM routine")
    log.add_argument("session", choices=("am", "pm"))
    log.add_argument("product_ids", type=int, nargs="+")
    log.add_argument("--date", type=date.fromisoformat, default=date.today())

    show = commands.add_parser("show", help="show a day's routine")
    show.add_argument("--date", type=date.fromisoformat, default=date.today())

    check = commands.add_parser("check", help="check the saved list for a product")
    check.add_argument("product_id", type=int)
    check.add_argument("--sensitivity", action="append", default=[], type=nonblank)

    ingredients = commands.add_parser("ingredients", help="run an optional Claude fallback")
    ingredients.add_argument("product_id", type=int)
    source = ingredients.add_mutually_exclusive_group(required=True)
    source.add_argument("--web", action="store_true", help="search for a cited ingredient list")
    source.add_argument("--label", type=Path, help="read a photo of the ingredient label")

    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    try:
        if args.command == "add":
            with connect_database() as connection:
                product_id, barcode = add_product(connection, args)
            print(f"Product ID: {product_id}", flush=True)
            with connect_database() as connection:
                if barcode and not connection.execute(
                    "SELECT 1 FROM staging.product_ingredient_terms WHERE product_id = %s AND lookup_id IS NOT NULL LIMIT 1",
                    (product_id,),
                ).fetchone():
                    print(lookup_ingredients(connection, product_id))
                print(check_product(connection, product_id, args.sensitivity))
            return

        with connect_database() as connection:
            if args.command == "log":
                result = log_routine(connection, args)
            elif args.command == "show":
                result = show_routine(connection, args)
            elif args.command == "check":
                result = check_product(connection, args.product_id, args.sensitivity)
            else:
                result = save_fallback(connection, args.product_id, args.label, os.environ["SKIN_MODEL"])
        print(result)
    except (KeyError, OSError, ValueError, anthropic.APIError, psycopg.Error, BotoCoreError, ClientError) as exc:
        parser.exit(1, f"Routine command failed: {exc}\n")


if __name__ == "__main__":
    main()
