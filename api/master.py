import datetime
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlalchemy.orm import Session

from api.analytics import build_analytics
from api.bookings import get_free_times, only_digits
from db import get_db
from models import Appointment, Service

router = APIRouter()
templates = Jinja2Templates(directory="templates")


def back_to_master(tab, message, **extra):
    """Возвращает мастера на нужную вкладку с сообщением."""
    params = {"tab": tab, "msg": message, **extra}
    return RedirectResponse("/master?" + urlencode(params), status_code=303)


def finish_past_appointments(db):
    """Прошедшие записи со статусом «Запланировано» становятся «Завершено»."""
    today = datetime.date.today().isoformat()
    db.query(Appointment).filter(
        Appointment.status == "Запланировано",
        Appointment.date < today,
    ).update({"status": "Завершено"})
    db.commit()


@router.get("/master", response_class=HTMLResponse)
def master_page(
    request: Request,
    tab: str = "records",
    status: str = "all",
    date_from: str = "",
    date_to: str = "",
    period: str = "month",
    analytics_from: str = "",
    analytics_to: str = "",
    add_date: str = "",
    msg: str = "",
    db: Session = Depends(get_db),
):
    finish_past_appointments(db)

    services = db.query(Service).order_by(Service.id).all()
    context = {
        "tab": tab,
        "message": msg,
        "services": services,
        "prices": {s.name: s.base_price for s in services},
        "today": datetime.date.today().isoformat(),
        "selected_status": status,
        "date_from": date_from,
        "date_to": date_to,
    }

    if tab == "records":
        query = db.query(Appointment)
        if status != "all":
            query = query.filter(Appointment.status == status)
        if date_from:
            query = query.filter(Appointment.date >= date_from)
        if date_to:
            query = query.filter(Appointment.date <= date_to)
        context["appointments"] = query.order_by(Appointment.date.desc(), Appointment.time.desc()).all()

    if tab == "add":
        add_date = add_date or datetime.date.today().isoformat()
        context["add_date"] = add_date
        context["free_times"] = get_free_times(db, add_date)

    if tab == "analytics":
        context.update(build_analytics(period, analytics_from, analytics_to))

    return templates.TemplateResponse(request=request, name="master.html", context=context)


@router.post("/master/status")
def change_status(
    appointment_id: int = Form(...),
    new_status: str = Form(...),
    status_filter: str = Form("all"),
    date_from: str = Form(""),
    date_to: str = Form(""),
    db: Session = Depends(get_db),
):
    appointment = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if appointment and appointment.status != "Завершено" and appointment.status != "Отменено" \
            and new_status in ("Запланировано", "Завершено", "Отменено"):
        appointment.status = new_status
        db.commit()

    return back_to_master("records", "Статус обновлён", status=status_filter, date_from=date_from, date_to=date_to)


@router.post("/master/add")
def add_appointment(
    client_name: str = Form(...),
    client_last_name: str = Form(""),
    client_phone_number: str = Form(""),
    service: str = Form(...),
    price: int = Form(...),
    date: str = Form(...),
    time: str = Form(...),
    status: str = Form("Запланировано"),
    db: Session = Depends(get_db),
):
    chosen_service = db.query(Service).filter(Service.name == service).first()
    if chosen_service is None or not client_name.strip():
        return back_to_master("add", "Заполните имя и выберите услугу", add_date=date)

    if client_phone_number.strip() and len(only_digits(client_phone_number)) < 10:
        return back_to_master("add", "Введите номер телефона полностью", add_date=date)

    if time not in get_free_times(db, date):
        return back_to_master("add", "Это время уже занято", add_date=date)

    last_booking_id = db.query(func.max(Appointment.booking_id)).scalar() or 0

    db.add(
        Appointment(
            booking_id=last_booking_id + 1,
            date=date,
            time=time,
            client_name=client_name.strip(),
            client_last_name=client_last_name.strip(),
            client_phone_number=client_phone_number.strip(),
            service=chosen_service.name,
            duration_minutes=chosen_service.duration_minutes,
            price=price,
            status=status if status in ("Запланировано", "Завершено") else "Запланировано",
        )
    )
    db.commit()
    return back_to_master("records", "Запись добавлена")


@router.post("/master/services/add")
def add_service(
    name: str = Form(...),
    base_price: int = Form(...),
    duration_minutes: int = Form(60),
    db: Session = Depends(get_db),
):
    name = name.strip()
    if not name or base_price < 0:
        return back_to_master("services", "Введите название и корректную стоимость")
    if db.query(Service).filter(Service.name == name).first():
        return back_to_master("services", "Такая услуга уже есть")

    db.add(Service(name=name, base_price=base_price, duration_minutes=duration_minutes))
    db.commit()
    return back_to_master("services", "Услуга добавлена")


@router.post("/master/services/update")
def update_service(
    service_id: int = Form(...),
    base_price: int = Form(...),
    duration_minutes: int = Form(...),
    db: Session = Depends(get_db),
):
    service = db.query(Service).filter(Service.id == service_id).first()
    if service is None or base_price < 0:
        return back_to_master("services", "Не удалось сохранить изменения")

    service.base_price = base_price
    service.duration_minutes = duration_minutes
    db.commit()
    return back_to_master("services", "Услуга обновлена")


@router.post("/master/services/delete")
def delete_service(service_id: int = Form(...), db: Session = Depends(get_db)):
    service = db.query(Service).filter(Service.id == service_id).first()
    if service is None:
        return back_to_master("services", "Услуга не найдена")

    db.delete(service)
    db.commit()
    return back_to_master("services", "Услуга удалена")
