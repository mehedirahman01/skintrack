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
| App | Streamlit | http://127.0.0.1:8501 |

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

### Day 3 command line

With PostgreSQL running, install `requirements-dev.txt` in the project virtual
environment and apply these migrations once per database:

```bash
docker compose exec -T postgres psql -U skintrack -d skintrack -v ON_ERROR_STOP=1 \
  < sql/migrations/002_product_ingredient_terms.sql
docker compose exec -T postgres psql -U skintrack -d skintrack -v ON_ERROR_STOP=1 \
  < sql/migrations/003_comedogenicity_evidence.sql
```

Add a product by brand and name. Include `--barcode` if you know it. When a
barcode is supplied, the command tries Open Beauty Facts if no saved list is
available. Use the printed product ID in the other commands:

```bash
python scripts/routine.py add 'SkinTrack Demo' 'Gentle Cleanser' --sensitivity Glycerol
python scripts/routine.py log am 1
python scripts/routine.py show
python scripts/routine.py check 1 --sensitivity Glycerol
```

`log` accepts multiple product IDs and an optional `--date YYYY-MM-DD`.
`--sensitivity` can be repeated to check more terms. Checks also flag two
ingredients with published rabbit-ear assay evidence. They report the source
without assigning a pore-clogging score to a finished product.

When catalog search misses, you can explicitly request either Claude fallback:

```bash
python scripts/routine.py ingredients 1 --web
python scripts/routine.py ingredients 1 --label /path/to/product-label.jpg
```

Both can incur API charges. The web option reuses a saved list if present and
stores a source link for new results. The label option requires SeaweedFS and
its bucket to be running. Use a photo that shows only the product label. The
photo is sent to Claude for transcription and stored in the local raw bucket.
Review the returned list against the package, then use `check` to see matches.

### Run the SQL demo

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

### Check a reported ingredient sensitivity

Run the ingredient terms migration once per database before using either ingredient check:

```bash
docker compose exec -T postgres psql -U skintrack -d skintrack -v ON_ERROR_STOP=1 \
  < sql/migrations/002_product_ingredient_terms.sql
```

Replace the example ID and ingredient with the product and term you want to check:

```bash
docker compose exec -T postgres psql -U skintrack -d skintrack -v ON_ERROR_STOP=1 \
  -v product_id=1 -v sensitivity='Glycerol' < sql/check_sensitivity.sql
```

For the demo label `Aqua, Glycerin`, this reports `Glycerin` as the matched term
and includes the saved lookup ID and source. The check prefers a manual list, followed by a label transcription, barcode
lookup, and web result. It uses the newest successful list within each source.
It compares whole comma- or semicolon-separated terms with a small alias list.
A missing match means the rule found no matching term in the saved text. Use the
package label to verify the formulation. The check does not save the sensitivity.

### Check an ingredient pair in a routine

Choose a date with a routine entry and specify `am` or `pm`:

```bash
docker compose exec -T postgres psql -U skintrack -d skintrack -v ON_ERROR_STOP=1 \
  -v log_date="$(date +%F)" -v time_of_day=am \
  -v first_ingredient=water -v second_ingredient=glycerol < sql/check_routine_pair.sql
```

The result shows whether the two terms appear in that session and identifies the
products and saved lookup IDs that matched. If some logged products lack ingredient
lists, the check reports the gap when it cannot find the pair. Water and glycerol
are examples for testing the query. A match means the ingredients were found in
the same session. Compatibility rules are a separate step.

## Day 4 warehouse

dbt runs the SQL transformations in PostgreSQL. `dbt build` loads the CSV
reference tables, builds the staging views and marts, then runs their data
tests. No image inference runs during a build.

With PostgreSQL running, apply the Day 3 ingredient terms migration above if
it hasn't been applied. From the repository root, use a Python 3.12 environment:

```bash
python3.12 -m venv .venv/dbt
.venv/dbt/bin/pip install -r dbt/requirements.txt
.venv/dbt/bin/dotenv run --no-override -- sh -c '
  export DBT_ENV_SECRET_POSTGRES_PASSWORD="$POSTGRES_PASSWORD"
  exec .venv/dbt/bin/dbt build --project-dir dbt --profiles-dir dbt
'
```

The staging models use the most recently successful usable model and prompt
version as one comparable series. The trend marts compare the same camera
angle across two seven-day windows, requiring at least two observed days
per window. The profile uses a five-day baseline within the first seven
days, then a rolling 30-day estimate. User corrections take priority.
Add sensitivities as a `sensitivities` array in a user profile event.

The product ranking compares next-day score changes on days a product was
logged against other logged days, with at least three observations per group.
It reports associations. Products used together and other changes can affect
the same scores. The starter evidence seeds cover only the included rules.
`marts.skin_summary` is the input for Day 5 text generation and leaves
numerical severity scores in the underlying marts.

### Run the synthetic warehouse demo

The fixture creates 60 days of invented observations and routine logs,
including a planted product association. It deliberately has no image
files. Use a fresh demo database that Airflow does not target:

```bash
docker compose exec -T postgres createdb -U skintrack skintrack_day4_demo
for file in sql/init/02_schemas.sql sql/init/03_raw_tables.sql \
  sql/migrations/002_product_ingredient_terms.sql sql/demo_day4.sql; do
  docker compose exec -T postgres psql -U skintrack -d skintrack_day4_demo \
    -v ON_ERROR_STOP=1 < "$file" || break
done
```

Run the build command above with `POSTGRES_DB=skintrack_day4_demo` set
before `.venv/dbt/bin/dotenv`. Then inspect the ranking:

```bash
docker compose exec -T postgres psql -U skintrack -d skintrack_day4_demo \
  -c 'SELECT product_name, condition, used_days, comparison_days, association_rank FROM marts.culprit_ranking;'
```

## Day 5 nightly pipeline

The existing `analyze_photos` DAG runs at **03:15 Europe/Berlin**. It ingests
new photos, imports completed Claude batches, submits up to 25 pending
photos if no batch is active, runs `dbt build`, and saves a short text
summary of the latest dbt snapshot. Requests are matched back to photos by
ID. A batch that is still processing is checked on the next run. dbt and
the summary use results already imported, so new findings may appear on
a later night. A valid result for the same model and prompt is reused.

Apply the Day 4 ingredient-terms migration first, then apply the nightly
migration and rebuild the Airflow image:

```bash
docker compose exec -T postgres psql -U skintrack -d skintrack -v ON_ERROR_STOP=1 \
  < sql/migrations/004_nightly_pipeline.sql
docker compose build airflow-scheduler
```

Paid tasks are disabled unless `SKINTRACK_ENABLE_AI=true` is set in `.env`.
With the default setting, a run can ingest photos locally and build dbt
without making Claude calls. When you choose to enable the paid steps,
recreate the Airflow services with `docker compose up -d`, then use the
Airflow UI to unpause the DAG or trigger a run. Photo batches send the
prepared JPEG to Claude. The summary step sends selected dbt findings and
trends without selfies or numerical severity scores. It reuses the saved
text when that input, the prompt version, and the summary model are unchanged.

To inspect progress without rerunning anything:

```bash
docker compose exec -T postgres psql -U skintrack -d skintrack \
  -c 'SELECT batch_key, remote_id, state, created_at FROM pipeline.photo_batches ORDER BY created_at DESC LIMIT 10;' \
  -c 'SELECT observed_on, generated_at, summary FROM marts.generated_skin_summaries WHERE summary IS NOT NULL ORDER BY observed_on DESC, generated_at DESC LIMIT 1;'
```

If a batch stays in `submitting`, check the Airflow task log and the
provider's batch history before retrying. If the provider accepted it,
record its confirmed ID on that reservation and change the state to
`submitted` so the next run can import it. Mark the reservation
`rejected` only if you confirmed no batch was accepted. An unfinished
summary reservation also requires review before regeneration. These
reservations prevent automatic retries from sending the same paid work
again after an ambiguous failure.

## Day 6 dashboard

With PostgreSQL running, apply the Day 3 and Day 5 migrations and build the
Day 4 warehouse. Then launch Streamlit from the repository root:

```bash
.venv/bin/python -m pip install -r app/requirements.txt
.venv/bin/python -m streamlit run app/streamlit_app.py
```

Open [SkinTrack on localhost](http://127.0.0.1:8501). The app shows saved
observations and trends in words, lets you add products and log morning and
evening use, and saves profile corrections for the next dbt build. It reads
ingredient evidence and same-session notes from the warehouse. For a product's
ingredient list, use the [Day 3 lookup](#look-up-ingredients-by-barcode) or
[manual entry](#save-ingredients-from-a-label).

Use **Queue a selfie** on the overview to save a photo to the local inbox.
The dashboard makes no Claude calls. Photo scoring and text summaries are
handled by the nightly DAG when its paid steps are enabled.

To open the dashboard with a fictional Day 4 database you already built, apply
the Day 5 migration to that database and set `POSTGRES_DB` for the app:

```bash
docker compose exec -T postgres psql -U skintrack -d skintrack_day4_demo \
  -v ON_ERROR_STOP=1 < sql/migrations/004_nightly_pipeline.sql
POSTGRES_DB=skintrack_day4_demo .venv/bin/python -m streamlit run app/streamlit_app.py
```

The app labels the database as a demo and disables selfie uploads there.
If the demo has no generated summary, the overview shows the saved
observations in words.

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
