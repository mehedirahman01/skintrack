# SkinTrack

A data engineering portfolio project: selfies and skincare routine logs flow through
Airflow into a raw storage zone and a layered Postgres warehouse, dbt models track how
each skin concern changes, and the app explains the changes in plain words.

## Stack

| Part | Tool | Local address |
| --- | --- | --- |
| Orchestration | Apache Airflow 3.4 | http://localhost:8080 |
| Raw zone (S3 API) | SeaweedFS | S3 API http://localhost:8333, file browser http://localhost:8888 |
| Warehouse | Postgres 16 (schemas `raw`, `staging`, `marts`) | localhost:5433 |
| Transformations | dbt (day 4) | |
| App | Streamlit (day 6) | |

MinIO was the original choice for the raw zone, but the project was archived in 2026
and no longer publishes Docker images. SeaweedFS speaks the same S3 API, so the
pipeline code works unchanged against AWS S3 later.

## Run it

You need Docker Desktop (or Docker Engine with Compose).

```bash
cp .env.example .env          # then change the passwords (letters and digits only)
docker compose up -d --build  # first start takes a few minutes
```

Then open http://localhost:8080, find the `hello_pipeline` DAG and press Trigger.
All three tasks should turn green. Check the results:

```bash
docker compose exec postgres psql -U skintrack -d skintrack \
  -c "select * from raw.pipeline_heartbeats;"
```

The JSON file it wrote shows up at http://localhost:8888/buckets/skintrack-raw/heartbeats/.

Stop with `docker compose down`. Add `-v` to also delete all data and start fresh
(the SQL in `sql/init` only runs on a fresh database).

## Try the routine log

With PostgreSQL running, run this from the repository root:

```bash
docker compose exec -T postgres psql -U skintrack -d skintrack -v ON_ERROR_STOP=1 \
  < sql/demo_routine.sql
```

This adds a fictional `SkinTrack Demo` cleanser, records an `am` use for today's
database date, and shows the joined product name, date, and time of day. Running
it again on the same day reuses the product and routine entry. The example uses
only PostgreSQL and makes no API calls.

### Save ingredients from a label

Find the ID of an existing product:

```bash
docker compose exec postgres psql -U skintrack -d skintrack \
  -c 'SELECT product_id, brand, name FROM raw.products ORDER BY product_id;'
```

Replace `1` with that ID and replace the example text with the label's ingredient list:

```bash
docker compose exec -T postgres psql -U skintrack -d skintrack -v ON_ERROR_STOP=1 \
  -v product_id=1 -v ingredients='Aqua, Glycerin' < sql/record_ingredients.sql
```

The saved row records `manual` as its source. Submitting the same list again
returns the existing lookup ID. Entering a different list saves a new row and
preserves the previous entry.

### Look up ingredients by barcode

With PostgreSQL running, install `requirements-dev.txt` in your virtual environment.
When adding a product in `psql`, include the barcode from its package and return its ID:

```sql
INSERT INTO raw.products (brand, name, barcode)
VALUES ('Your brand', 'Your product', '0123456789012')
RETURNING product_id;
```

Replace the example values with the actual product details. Use the returned ID here:

```bash
python scripts/lookup_ingredients.py 1
```

SkinTrack queries [Open Beauty Facts](https://world.openbeautyfacts.org/) and saves
the source URL and response. Subsequent runs reuse a successful result for the
same barcode. If no ingredient list is available, you can enter the label manually.

If you don't know the barcode, search by brand or product name first:

```bash
python scripts/lookup_ingredients.py --search "Dove Original"
```

Search shows up to ten catalog candidates without saving anything. Compare the
brand, product name and size with your package before using a candidate's barcode
in the product insert above. If you can't confirm a match, use manual label entry.

## Layout

```
airflow/      Airflow image and extra Python packages
dags/         Airflow DAGs
sql/init/     Database, schemas and raw tables, created on first start
dbt/          dbt project (day 4)
app/          Streamlit app (day 6)
data/photos/  Local photos; ignored by git, never commit them
```

## Not medical advice

SkinTrack describes visible changes in your own photos. It does not diagnose skin
conditions. See a dermatologist for anything painful, spreading or changing.
