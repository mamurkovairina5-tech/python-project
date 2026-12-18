import datetime
from urllib.parse import quote, unquote, urlencode

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlalchemy.orm import Session

from db import get_db
from models import Appointment, Service

router = APIRouter()
templates = Jinja2Templates(directory="templates")

WORK_HOURS = ["08:00", "10:00", "12:00", "14:00", "16:00"]
WEEKDAYS = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]


def get_services(db):
    return db.query(Service).order_by(Service.id).all()


def only_digits(text):
    """Оставляет в строке только цифры."""
    return "".join(ch for ch in text if ch.isdigit())


def phone_key(phone):
    """Последние 10 цифр номера."""
    return only_digits(phone)[-10:]


def remember_client(response, name, last_name, phone):
    """Запоминает данные клиента в cookie на 30 дней, чтобы подставить их в следующую запись."""
    month = 60 * 60 * 24 * 30
    response.set_cookie("client_name", quote(name), max_age=month)
    response.set_cookie("client_last_name", quote(last_name), max_age=month)
    response.set_cookie("client_phone", quote(phone), max_age=month)


def get_saved_client(request):
    """Достаёт из cookie данные клиента, если он уже записывался."""
    return {
        "name": unquote(request.cookies.get("client_name", "")),
        "last_name": unquote(request.cookies.get("client_last_name", "")),
        "phone": unquote(request.cookies.get("client_phone", "")),
    }


def fix_date(text):
    """Превращает текст в дату: не раньше сегодня и только рабочий день (пн-пт)."""
    today = datetime.date.today()
    try:
        day = datetime.date.fromisoformat(text)
    except ValueError:
        day = today
    day = max(day, today)
    while day.weekday() >= 5:
        day += datetime.timedelta(days=1)
    return day


def get_next_workdays(count=7):
    """Ближайшие рабочие дни — для кнопок выбора даты."""
    days = []
    day = datetime.date.today()
    while len(days) < count:
        if day.weekday() < 5:
            days.append({"iso": day.isoformat(), "label": f"{WEEKDAYS[day.weekday()]} {day:%d.%m}"})
        day += datetime.timedelta(days=1)
    return days


def get_free_times(db, date_iso):
    """Свободное время на дату = все часы работы минус время неотменённых записей."""
    rows = db.query(Appointment).filter(
        Appointment.date == date_iso,
        Appointment.status != "Отменено",
    ).all()
    busy = [row.time for row in rows]
    free = [t for t in WORK_HOURS if t not in busy]

    if date_iso == datetime.date.today().isoformat():
        now = datetime.datetime.now().strftime("%H:%M")
        free = [t for t in free if t > now]
    return free


def go_to_book(step, service, date, time="", error=""):
    """Перенаправляет обратно на страницу записи с нужным шагом и сообщением."""
    params = {"step": step, "service": service, "date": date, "time": time, "error": error}
    return RedirectResponse("/book?" + urlencode(params), status_code=303)


@router.get("/book", response_class=HTMLResponse)
def book_page(
    request: Request,
    step: int = 1,
    service: str = "",
    date: str = "",
    time: str = "",
    error: str = "",
    db: Session = Depends(get_db),
):
    services = get_services(db)
    names = [s.name for s in services]
    if service not in names:
        service = names[0] if names else ""

    chosen_date = fix_date(date)
    free_times = get_free_times(db, chosen_date.isoformat())

    if step not in (1, 2, 3):
        step = 1
    if step == 3 and time not in free_times:
        step = 2
        error = "Выберите свободное время"

    return templates.TemplateResponse(
        request=request,
        name="book.html",
        context={
            "step": step,
            "services": services,
            "selected_service": service,
            "selected_date": chosen_date.isoformat(),
            "selected_date_text": chosen_date.strftime("%d.%m.%Y"),
            "today": datetime.date.today().isoformat(),
            "week_days": get_next_workdays(),
            "free_times": free_times,
            "selected_time": time,
            "error": error,
            "saved": get_saved_client(request),
        },
    )


@router.post("/book/confirm")
def confirm_booking(
    service: str = Form(...),
    date: str = Form(...),
    time: str = Form(...),
    client_name: str = Form(...),
    client_last_name: str = Form(""),
    client_phone_number: str = Form(...),
    db: Session = Depends(get_db),
):
    date_iso = fix_date(date).isoformat()

    chosen_service = db.query(Service).filter(Service.name == service).first()
    if chosen_service is None:
        return go_to_book(1, service, date_iso, error="Выберите услугу")

    if time not in get_free_times(db, date_iso):
        return go_to_book(2, service, date_iso, error="Это время уже занято, выберите другое")

    if not client_name.strip():
        return go_to_book(3, service, date_iso, time, error="Введите имя")

    if len(only_digits(client_phone_number)) < 10:
        return go_to_book(3, service, date_iso, time, error="Введите номер телефона полностью, например +7 (999) 000-00-00")

    last_booking_id = db.query(func.max(Appointment.booking_id)).scalar() or 0

    appointment = Appointment(
        booking_id=last_booking_id + 1,
        date=date_iso,
        time=time,
        client_name=client_name.strip(),
        client_last_name=client_last_name.strip(),
        client_phone_number=client_phone_number.strip(),
        service=chosen_service.name,
        duration_minutes=chosen_service.duration_minutes,
        price=chosen_service.base_price,
        status="Запланировано",
    )
    db.add(appointment)
    db.commit()

    response = RedirectResponse(f"/confirmed/{appointment.id}", status_code=303)
    remember_client(response, appointment.client_name, appointment.client_last_name, appointment.client_phone_number)
    return response


@router.get("/confirmed/{appointment_id}", response_class=HTMLResponse)
def confirmed_page(request: Request, appointment_id: int, db: Session = Depends(get_db)):
    appointment = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if appointment is None:
        return RedirectResponse("/", status_code=303)

    date_text = datetime.date.fromisoformat(appointment.date).strftime("%d.%m.%Y")
    return templates.TemplateResponse(
        request=request,
        name="confirmed.html",
        context={"master": "Алина", "appointment": appointment, "date_text": date_text},
    )
