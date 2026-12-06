"""Search for products by name or look up a saved product's ingredients."""

import argparse
import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import psycopg
from dotenv import load_dotenv
from psycopg.types.json import Jsonb


def fetch_json(url: str) -> dict:
    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "SkinTrack/0.1 (https://github.com/mehedirahman01/skintrack)",
        },
    )
    with urlopen(request, timeout=10) as response:
        return json.load(response)


def fetch_product(url: str) -> dict:
    try:
        payload = fetch_json(url)
    except HTTPError as exc:
        if exc.code != 404:
            raise
        with exc:
            payload = json.load(exc)

    if not isinstance(payload, dict) or payload.get("status") not in (0, 1):
        raise ValueError("Unexpected response from Open Beauty Facts")
    if payload["status"] == 1 and not isinstance(payload.get("product"), dict):
        raise ValueError("Open Beauty Facts returned a product without product details")
    return payload


def search_products(query: str) -> list[str]:
    query = query.strip()
    if not query:
        raise ValueError("Enter a product or brand name to search")
    params = urlencode({
        "search_terms": query,
        "search_simple": 1,
        "action": "process",
        "json": 1,
        "page_size": 10,
        "fields": "code,product_name,brands,quantity",
    })
    payload = fetch_json(f"https://world.openbeautyfacts.org/cgi/search.pl?{params}")
    if not isinstance(payload, dict) or not isinstance(payload.get("products"), list):
        raise ValueError("Unexpected search response from Open Beauty Facts")

    matches = []
    seen_barcodes = set()
    for product in payload["products"]:
        if not isinstance(product, dict):
            continue
        barcode = str(product.get("code", ""))
        if not re.fullmatch(r"[0-9]+", barcode) or barcode in seen_barcodes:
            continue
        seen_barcodes.add(barcode)
        matches.append(" | ".join((
            barcode,
            product.get("brands") or "Unknown brand",
            product.get("product_name") or "Unnamed product",
            product.get("quantity") or "Unknown size",
        )))
    return matches


def lookup_ingredients(connection, product_id: int) -> str:
    # Serialize lookups for the same product so simultaneous requests share a hit.
    product = connection.execute(
        "SELECT barcode FROM raw.products WHERE product_id = %s FOR UPDATE",
        (product_id,),
    ).fetchone()
    if product is None:
        raise ValueError(f"No product with ID {product_id}")
    barcode = product[0]
    if not barcode or not re.fullmatch(r"[0-9]+", barcode):
        raise ValueError("This product needs a numeric barcode")

    url = f"https://world.openbeautyfacts.org/api/v2/product/{barcode}.json"
    cached = connection.execute(
        """
        SELECT ingredients_text FROM raw.ingredient_lookups
        WHERE product_id = %s AND source = 'open_beauty_facts'
          AND source_url = %s AND found
        ORDER BY lookup_id DESC LIMIT 1
        """,
        (product_id, url),
    ).fetchone()
    if cached:
        return f"Saved Open Beauty Facts ingredients: {cached[0]}"

    payload = fetch_product(url)
    ingredients = None
    if payload["status"] == 1:
        text = payload["product"].get("ingredients_text")
        if isinstance(text, str) and text.strip():
            ingredients = text

    connection.execute(
        """
        INSERT INTO raw.ingredient_lookups
            (product_id, source, found, ingredients_text, source_url, raw_response)
        VALUES (%s, 'open_beauty_facts', %s, %s, %s, %s)
        """,
        (product_id, ingredients is not None, ingredients, url, Jsonb(payload)),
    )
    if ingredients is None:
        return "No ingredient list found. You can enter the label manually."
    return f"Open Beauty Facts ingredients: {ingredients}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("product_id", nargs="?", type=int, help="ID of a product with a barcode")
    mode.add_argument("--search", metavar="NAME", help="find candidate barcodes by brand or name")
    args = parser.parse_args()
    if args.search is not None:
        try:
            matches = search_products(args.search)
        except (OSError, ValueError) as exc:
            parser.exit(1, f"Search failed: {exc}\n")
        if matches:
            print("Barcode | Brand | Product | Size")
            print(*matches, sep="\n")
        else:
            print("No matching products with barcodes found. Try a different name or enter the label manually.")
        return

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    try:
        with connect_database() as connection:
            result = lookup_ingredients(connection, args.product_id)
    except (KeyError, OSError, ValueError, psycopg.Error) as exc:
        parser.exit(1, f"Lookup failed: {exc}\n")
    print(result)


def connect_database():
    return psycopg.connect(
        host="127.0.0.1",
        port=5433,
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=5,
    )


if __name__ == "__main__":
    main()
