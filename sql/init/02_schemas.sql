-- Three layers, one schema each:
--   raw     : data exactly as it arrived (loaded by Airflow)
--   staging : cleaned and typed (built by dbt, day 4)
--   marts   : tables the app reads (built by dbt, day 4)
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS marts;
