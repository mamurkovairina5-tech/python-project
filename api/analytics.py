import base64
import calendar
import datetime
import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from db import engine

BERRY = "#6B1D3F"
ROSE = "#E4788A"
LILAC = "#B9A3D6"
SAGE = "#8FB09A"


def get_period(period, date_from, date_to):
    """Возвращает первый и последний день выбранного периода."""
    today = datetime.date.today()
    month_start = today.replace(day=1)
    month_end = today.replace(day=calendar.monthrange(today.year, today.month)[1])

    if period == "week":
        start = today - datetime.timedelta(days=today.weekday())
        end = start + datetime.timedelta(days=6)
    elif period == "year":
        start = datetime.date(today.year, 1, 1)
        end = datetime.date(today.year, 12, 31)
    elif period == "custom":
        try:
            start = datetime.date.fromisoformat(date_from)
            end = datetime.date.fromisoformat(date_to)
        except ValueError:
            start, end = month_start, month_end
    else:
        start, end = month_start, month_end

    if start > end:
        start, end = end, start
    return start, end


def to_image(fig):
    """Превращает график matplotlib в текст base64, который можно вставить в HTML."""
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buffer.getvalue()).decode("utf-8")


def line_chart(labels, values):
    """Линейный график: выручка за выбранный период."""
    fig, ax = plt.subplots(figsize=(6, 3.2))
    x = np.arange(len(labels))
    ax.plot(x, values, color=BERRY, marker="o", linewidth=2.5)
    ax.fill_between(x, values, color=BERRY, alpha=0.08)
    step = max(1, len(labels) // 10)
    ax.set_xticks(x[::step])
    ax.set_xticklabels(labels[::step], rotation=45, ha="right")
    ax.set_ylim(bottom=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", color="#E9DCE2", linewidth=0.8)
    ax.set_axisbelow(True)
    return to_image(fig)


def bar_chart(labels, values, color):
    """Горизонтальные столбики: по одной строке на услугу."""
    if len(values) == 0:
        return None
    fig, ax = plt.subplots(figsize=(6, 0.55 * len(labels) + 1.2))
    y = np.arange(len(labels))
    bars = ax.barh(y, values, color=color)
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.invert_yaxis()
    ax.bar_label(bars, padding=4)
    ax.margins(x=0.15)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return to_image(fig)


def donut_chart(done, cancelled):
    """Кольцевая диаграмма: завершённые и отменённые записи."""
    if done + cancelled == 0:
        return None
    fig, ax = plt.subplots(figsize=(3.6, 3.6))
    ax.pie(
        [done, cancelled],
        labels=["Завершено", "Отменено"],
        colors=[SAGE, ROSE],
        autopct="%1.0f%%",
        pctdistance=0.79,
        startangle=90,
        wedgeprops={"width": 0.42, "edgecolor": "white"},
    )
    return to_image(fig)


def build_analytics(period, date_from, date_to):
    """Считает всю аналитику через pandas и numpy и рисует 4 графика."""
    start, end = get_period(period, date_from, date_to)

    df = pd.read_sql("SELECT date, service, price, status FROM appointments", engine)
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"])

    in_period = df[(df["date"] >= pd.Timestamp(start)) & (df["date"] <= pd.Timestamp(end))]
    done = in_period[in_period["status"] == "Завершено"]
    cancelled = in_period[in_period["status"] == "Отменено"]
    not_cancelled = in_period[in_period["status"] != "Отменено"]

    revenue = int(np.sum(done["price"]))
    average_check = int(np.mean(done["price"])) if len(done) > 0 else 0
    total_finished = len(done) + len(cancelled)
    cancel_percent = int(np.round(len(cancelled) / total_finished * 100)) if total_finished > 0 else 0

    if (end - start).days <= 31:
        steps = pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq="D")
        revenue_by_step = done.groupby("date")["price"].sum().reindex(steps, fill_value=0)
        labels = [d.strftime("%d.%m") for d in steps]
    else:
        steps = pd.period_range(pd.Timestamp(start), pd.Timestamp(end), freq="M")
        revenue_by_step = done.groupby(done["date"].dt.to_period("M"))["price"].sum().reindex(steps, fill_value=0)
        labels = [m.strftime("%m.%Y") for m in steps]

    revenue_by_service = done.groupby("service")["price"].sum().sort_values(ascending=False)
    popularity = not_cancelled["service"].value_counts()

    return {
        "period": period,
        "analytics_from": start.isoformat(),
        "analytics_to": end.isoformat(),
        "revenue": revenue,
        "average_check": average_check,
        "done_count": len(done),
        "cancelled_count": len(cancelled),
        "cancel_percent": cancel_percent,
        "revenue_by_period_chart": line_chart(labels, revenue_by_step.values),
        "revenue_chart": bar_chart(list(revenue_by_service.index), revenue_by_service.values, BERRY),
        "popularity_chart": bar_chart(list(popularity.index), popularity.values, LILAC),
        "status_chart": donut_chart(len(done), len(cancelled)),
    }
