#!/usr/bin/env bash
# Build the fictional portfolio demo without starting Airflow or using APIs.
set -euo pipefail

cd "$(dirname "$0")/.."
demo_database=skintrack_day4_portfolio

if [[ ! -x .venv/dbt/bin/dbt || ! -x .venv/dbt/bin/dotenv ]]; then
    echo "Install the dbt environment from the README before running the demo." >&2
    exit 1
fi

docker compose up -d --wait postgres
database_exists=$(docker compose exec -T postgres sh -c '
    exec psql -U "$POSTGRES_USER" -d postgres -At -v ON_ERROR_STOP=1 -v demo_database="$1"
' sh "$demo_database" <<'SQL'
SELECT 1 FROM pg_database WHERE datname = :'demo_database';
SQL
)
if [[ "$database_exists" != 1 ]]; then
    docker compose exec -T postgres sh -c 'exec createdb -U "$POSTGRES_USER" "$1"' sh "$demo_database"
fi

demo_psql() {
    docker compose exec -T postgres sh -c '
        exec psql -U "$POSTGRES_USER" -d "$1" -v ON_ERROR_STOP=1
    ' sh "$demo_database"
}

for migration in     sql/init/02_schemas.sql     sql/init/03_raw_tables.sql     sql/migrations/002_product_ingredient_terms.sql     sql/migrations/004_nightly_pipeline.sql; do
    demo_psql < "$migration"
done
demo_psql < sql/demo_day4.sql

POSTGRES_DB="$demo_database" .venv/dbt/bin/dotenv run --no-override -- sh -c '
    export DBT_ENV_SECRET_POSTGRES_PASSWORD="$POSTGRES_PASSWORD"
    exec .venv/dbt/bin/dbt --no-send-anonymous-usage-stats build --project-dir dbt --profiles-dir dbt
'

demo_psql < sql/verify_portfolio_demo.sql
echo "Demo warehouse ready. Open the dashboard using the launch command in the README."
