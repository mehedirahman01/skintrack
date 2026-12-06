# SkinTrack

SkinTrack is a local data engineering portfolio project that tracks visible skin
changes alongside a skincare routine. It turns photo analyses and dated product
logs into a dashboard that describes trends in words, flags ingredient matches,
and shows which product uses were associated with a change.

## Run the portfolio demo

The demo uses 60 days of fictional observations and routines in a separate
PostgreSQL database. It needs Docker Compose and Python 3.12. It uses no API key,
personal photos, or running Airflow services.

From the repository root:

```bash
test -f .env || cp .env.example .env
python3.12 -m venv .venv/dbt
.venv/dbt/bin/pip install -r dbt/requirements.txt
./scripts/portfolio_demo.sh
```

The script starts PostgreSQL, loads the fixture, runs dbt and its tests, and
checks the expected results. A rerun reuses the saved fixture. It leaves the
personal database intact.

Then run Streamlit in the same terminal:

```bash
.venv/dbt/bin/pip install -r app/requirements.txt
POSTGRES_DB=skintrack_day4_portfolio .venv/dbt/bin/python -m streamlit run app/streamlit_app.py
```

Open [the local dashboard](http://127.0.0.1:8501). If that port is in use, add
`--server.port 8502` and open [port 8502](http://127.0.0.1:8502).

- **Overview** shows a canned summary for March 1, 2026, the latest date in the
  fixture. Oiliness is more pronounced, uneven texture is steady, and Demo
  Serum ranks first for the planted oiliness association.
- **Routine** shows the products logged for March 1. The evening session has a
  formulation review note with a source. You can also try logging a product.
- **Profile** shows a user correction and ingredient matches. The demo keeps
  any changes you make inside its separate database.

The fixture verifies the data flow from raw PostgreSQL records through dbt to
Streamlit. It supplies invented analysis rows in place of image processing.

## Architecture

```mermaid
flowchart LR
    inbox["Local selfie inbox"] --> ingest["Airflow · validate and ingest"]
    ingest --> images[("SeaweedFS · JPEGs")]
    ingest --> raw[("PostgreSQL · raw records")]
    app["Streamlit · routine and profile forms"] --> raw
    images --> batch["Airflow · Claude Batch API"]
    batch --> raw
    raw --> staging["dbt · staging views"]
    seeds["CSV reference seeds"] --> staging
    seeds --> marts[("PostgreSQL · dbt marts")]
    staging --> marts
    marts --> summary["Airflow · Claude text summary"]
    summary --> saved[("PostgreSQL · saved summaries")]
    marts --> dashboard["Streamlit · dashboard"]
    saved --> dashboard
```

| Component | Role |
| --- | --- |
| Docker Compose | Starts PostgreSQL, SeaweedFS and Airflow with local port bindings and persistent volumes. |
| Airflow | Orchestrates the nightly ingest, batch collection, dbt build and summary. |
| SeaweedFS | Stores JPEGs with an S3-compatible API. PostgreSQL keeps the object keys. |
| PostgreSQL | Preserves raw events and analysis attempts, runs the SQL, and stores the marts and summaries. |
| dbt | Builds reusable SQL models, loads reference data, and checks the resulting datasets. |
| Streamlit | Reads the warehouse and accepts local routine and profile entries. |

The personal pipeline offers opt-in Claude processing. It uses file fingerprints
to deduplicate ingestion, tracks batch submissions and reuses a saved summary
for the same input. Product ingredient records retain their source and lookup ID.
A synthetic demo never submits image or text requests.

## What the outputs mean

- **Trends** compare the same camera angle in two seven-day windows. Sparse
  windows show insufficient data. Severity scores stay in the warehouse.
- **Product patterns** compare next-day changes after logged days with and
  without a product. Co-use, lighting and other factors can influence the
  result. A high rank does not establish a cause.
- **Ingredient notes** use a small reference set and report the label term and
  source behind a match. Formulas vary and ingredient-level findings have
  limited implications for finished products.
- **Photo observations** depend on image quality and the analysis model. The
  model comparison was exploratory, and the synthetic demo does not measure
  real photo accuracy. SkinTrack describes visible cosmetic changes.

## Project guide

- [Personal setup and operations](docs/setup.md) for migrations, the nightly
  workflow, paid API opt-in, ingredient entry and dashboard launch.
- [Warehouse data model](docs/03_data_model.md) for the staging views, marts,
  and profile history.
- [Model comparison](docs/04_model_choice.md) for the initial experiment and
  selection criteria.
- [Product requirements](docs/01_requirements.md) for the intended workflows.
