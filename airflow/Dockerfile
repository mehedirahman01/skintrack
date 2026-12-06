FROM apache/airflow:3.4.0-python3.12

COPY airflow/requirements.txt /requirements.txt
RUN pip install --no-cache-dir -r /requirements.txt

# dbt has its own environment so its dependencies don't alter Airflow's.
COPY dbt/requirements.txt /dbt-requirements.txt
RUN python -m venv /home/airflow/dbt-venv \
    && /home/airflow/dbt-venv/bin/pip install --no-cache-dir -r /dbt-requirements.txt
