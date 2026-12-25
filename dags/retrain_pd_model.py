# Переобучение PD-модели в Airflow.
# pd_new_data: раз в 10 минут проверяет, пришёл ли файл с новыми клиентами, и отмечает Asset.
# pd_retrain: запускается, когда обновился Asset (пришли данные), или раз в неделю по расписанию.
#   check_drift >> retrain_model >> validate_model >> deploy_canary, в конце файл уходит в архив.
# check_drift завершается кодом 99, если дрейфа нет: Airflow пропускает остальные шаги.
import os
from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.providers.standard.sensors.bash import BashSensor
from airflow.sdk import DAG, Asset
from airflow.timetables.assets import AssetOrTimeSchedule
from airflow.timetables.trigger import CronTriggerTimetable

PROJECT = os.environ.get("PD_PROJECT", "/opt/project")
PYTHON = os.environ.get("PD_PYTHON", "/home/airflow/pd-venv/bin/python")
INCOMING = f"{PROJECT}/data/incoming/new_clients.csv"
NEW_DATA = Asset(f"file://{INCOMING}")
START = datetime(2026, 12, 1)


def step(name):
    return f"cd {PROJECT} && {PYTHON} -m src.pipeline.retrain {name}"


with DAG(
    "pd_new_data",
    schedule="*/10 * * * *",
    start_date=START,
    catchup=False,
    max_active_runs=1,
    tags=["pd-model"],
):
    # Нет файла за 9 минут: задача пропускается без ошибки
    wait = BashSensor(
        task_id="wait_new_data",
        bash_command=f"test -f {INCOMING}",
        poke_interval=30,
        timeout=540,
        mode="reschedule",
        soft_fail=True,
    )
    register = BashOperator(
        task_id="register_new_data",
        bash_command=f"wc -l {INCOMING}",
        outlets=[NEW_DATA],
    )
    wait >> register


with DAG(
    "pd_retrain",
    schedule=AssetOrTimeSchedule(
        timetable=CronTriggerTimetable("0 6 * * 1", timezone="UTC"), assets=NEW_DATA
    ),
    start_date=START,
    catchup=False,
    max_active_runs=1,
    tags=["pd-model"],
):
    check_drift = BashOperator(task_id="check_drift", bash_command=step("check"))
    retrain_model = BashOperator(task_id="retrain_model", bash_command=step("train"))
    validate_model = BashOperator(task_id="validate_model", bash_command=step("validate"))
    deploy_canary = BashOperator(task_id="deploy_canary", bash_command=step("deploy"))
    # Файл с новыми данными в архив, чтобы не запускал DAG снова
    archive = BashOperator(
        task_id="archive_new_data",
        bash_command=(
            f"mkdir -p {PROJECT}/data/incoming/done && "
            f"if [ -f {INCOMING} ]; then mv {INCOMING} "
            f"{PROJECT}/data/incoming/done/new_clients-$(date +%Y%m%d-%H%M%S).csv; fi"
        ),
        trigger_rule="all_done",
    )
    check_drift >> retrain_model >> validate_model >> deploy_canary >> archive
