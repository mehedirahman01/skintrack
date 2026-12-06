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
