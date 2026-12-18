import datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

engine = create_engine("sqlite:///./nails.db", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


def get_db():
    """Выдаёт сессию базы данных для одного запроса и закрывает её после ответа."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def to_iso_date(text):
    """Приводит дату к виду ГГГГ-ММ-ДД."""
    text = text.strip()
    if "." in text:
        return datetime.datetime.strptime(text, "%d.%m.%Y").date().isoformat()
    return datetime.date.fromisoformat(text).isoformat()


def load_appointments_from_csv(db):
    """Читает appointments.csv с помощью pandas и кладёт строки в базу."""
    from models import Appointment

    table = pd.read_csv("appointments.csv", dtype=str, encoding="utf-8-sig").fillna("")
    for _, row in table.iterrows():
        if not row["service"] or not row["date"] or not row["time"]:
            continue
        booking_id = row.get("booking_id", "")
        db.add(
            Appointment(
                booking_id=int(float(booking_id)) if booking_id else None,
                date=to_iso_date(row["date"]),
                time=row["time"].strip().zfill(5),
                client_name=row.get("client_name", "").strip() or "Клиент",
                client_last_name=row.get("client_last_name", "").strip(),
                client_phone_number=row.get("client_phone_number", "").strip(),
                service=row["service"].strip(),
                duration_minutes=int(float(row.get("duration_minutes", "") or 60)),
                price=int(float(row.get("price", "") or 0)),
                status=row.get("status", "").strip() or "Запланировано",
            )
        )
    db.commit()


def fill_services_from_appointments(db):
    """Если прайс-лист пуст — берём названия услуг из записей."""
    from models import Appointment, Service

    seen = set()
    for appt in db.query(Appointment).all():
        if appt.service in seen:
            continue
        seen.add(appt.service)
        db.add(Service(name=appt.service, duration_minutes=appt.duration_minutes, base_price=appt.price))
    db.commit()


def init_db():
    """Создаёт таблицы и при первом запуске наполняет их данными из CSV."""
    from models import Appointment, Service

    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        if db.query(Appointment).first() is None and Path("appointments.csv").exists():
            load_appointments_from_csv(db)
        if db.query(Service).first() is None:
            fill_services_from_appointments(db)
