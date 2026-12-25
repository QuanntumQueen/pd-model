# Airflow 3 и отдельное окружение с библиотеками проекта для шагов переобучения
FROM apache/airflow:3.3.2
USER airflow
COPY requirements-retrain.txt /tmp/requirements-retrain.txt
RUN python -m venv /home/airflow/pd-venv \
    && /home/airflow/pd-venv/bin/pip install --no-cache-dir -r /tmp/requirements-retrain.txt
