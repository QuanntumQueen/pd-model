# 1 версия формы на Streamlit(для сравнения размера образа)
import os
import requests
import streamlit as st

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
MODELS = {"v2: нейросеть (ONNX)": "/v2/predict", "v1: градиентный бустинг": "/predict"}
MONTHS = ["сентябрь", "август", "июль", "июнь", "май", "апрель"]
PAY_KEYS = ["PAY_0", "PAY_2", "PAY_3", "PAY_4", "PAY_5", "PAY_6"]
# Пример клиента с просрочкой 2 месяца
BILLS = [46000, 45000, 44000, 40000, 38000, 36000]
PAYMENTS = [0, 1500, 1500, 1500, 1500, 1500]
STATUSES = [2, 2, 0, 0, 0, 0]

st.set_page_config(page_title="PD-модель", page_icon=":bank:")
st.title("Оценка вероятности дефолта")

with st.sidebar:
    model = st.radio("Модель", list(MODELS))
    try:
        ok = requests.get(BACKEND_URL, timeout=2).ok
    except requests.RequestException:
        ok = False
    st.caption(f"Backend: {BACKEND_URL} ({'доступен' if ok else 'недоступен'})")

with st.form("client"):
    c1, c2 = st.columns(2)
    limit = c1.number_input("Кредитный лимит", min_value=1000, value=50000, step=1000)
    age = c2.number_input("Возраст", min_value=18, max_value=100, value=35)
    sex = c1.selectbox("Пол", [1, 2], index=1, format_func={1: "мужчина", 2: "женщина"}.get)
    education = c2.selectbox("Образование (код)", list(range(7)), index=2)
    marriage = c1.selectbox("Семейное положение (код)", list(range(4)), index=1)

    st.subheader("Последние 6 месяцев")
    st.caption("Статус: -2..0 нет долга или оплачено вовремя, 1..8 месяцев просрочки")
    rows = []
    for i, month in enumerate(MONTHS):
        a, b, c = st.columns(3)
        status = a.number_input(f"Статус, {month}", -2, 8, STATUSES[i])
        bill = b.number_input(f"Долг, {month}", value=BILLS[i], step=1000)
        pay = c.number_input(f"Платёж, {month}", min_value=0, value=PAYMENTS[i], step=500)
        rows.append((status, bill, pay))
    submitted = st.form_submit_button("Рассчитать")

if submitted:
    client = {
        "LIMIT_BAL": limit,
        "SEX": sex,
        "EDUCATION": education,
        "MARRIAGE": marriage,
        "AGE": age,
    }
    for i, (status, bill, pay) in enumerate(rows):
        client[PAY_KEYS[i]] = status
        client[f"BILL_AMT{i + 1}"] = bill
        client[f"PAY_AMT{i + 1}"] = pay
    try:
        r = requests.post(BACKEND_URL + MODELS[model], json=client, timeout=5)
        r.raise_for_status()
        result = r.json()
    except requests.RequestException as e:
        st.error(f"Backend не ответил: {e}")
    else:
        pd_value = result["default_probability"]
        st.metric("Вероятность дефолта", f"{pd_value:.1%}")
        if result["default_class"]:
            st.error(f"Высокий риск: PD выше порога {result['threshold']}")
        else:
            st.success(f"Низкий риск: PD ниже порога {result['threshold']}")
