import datetime
from urllib.parse import unquote, urlencode

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from api.bookings import phone_key
from api.master import finish_past_appointments
from db import get_db
from models import Appointment

router = APIRouter()
templates = Jinja2Templates(directory="templates")


@router.get("/my", response_class=HTMLResponse)
def my_bookings_page(request: Request, phone: str = "", msg: str = "", db: Session = Depends(get_db)):
    finish_past_appointments(db)

    phone = phone or unquote(request.cookies.get("client_phone", ""))

    searched = False
    error = ""
    upcoming = []
    history = []

    if phone:
        if len(phone_key(phone)) < 10:
            error = "Введите номер телефона полностью"
        else:
            searched = True
            today = datetime.date.today().isoformat()
            rows = db.query(Appointment).order_by(Appointment.date, Appointment.time).all()
            mine = [r for r in rows if phone_key(r.client_phone_number) == phone_key(phone)]
            upcoming = [r for r in mine if r.status == "Запланировано" and r.date >= today]
            history = [r for r in reversed(mine) if r not in upcoming]

    return templates.TemplateResponse(
        request=request,
        name="my_bookings.html",
        context={
            "phone": phone,
            "searched": searched,
            "error": error,
            "message": msg,
            "upcoming": upcoming,
            "history": history,
        },
    )


@router.post("/my/cancel")
def cancel_booking(
    appointment_id: int = Form(...),
    phone: str = Form(...),
    db: Session = Depends(get_db),
):
    appointment = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    today = datetime.date.today().isoformat()

    can_cancel = (
        appointment is not None
        and appointment.status == "Запланировано"
        and appointment.date >= today
        and phone_key(appointment.client_phone_number) == phone_key(phone)
    )

    if can_cancel:
        appointment.status = "Отменено"
        db.commit()
        message = "Запись отменена"
    else:
        message = "Не удалось отменить запись"

    return RedirectResponse("/my?" + urlencode({"phone": phone, "msg": message}), status_code=303)
