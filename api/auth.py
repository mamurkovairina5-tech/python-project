import hashlib

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

router = APIRouter()
templates = Jinja2Templates(directory="templates")

MASTER_PASSWORD = "alina2026"

TOKEN = hashlib.sha256(MASTER_PASSWORD.encode()).hexdigest()


@router.get("/login")
def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="login.html", context={"error": ""})


@router.post("/login")
def login(request: Request, password: str = Form(...)):
    if password != MASTER_PASSWORD:
        return templates.TemplateResponse(
            request=request, name="login.html", context={"error": "Неверный пароль"}
        )
    response = RedirectResponse("/master", status_code=303)
    response.set_cookie("master_token", TOKEN, httponly=True)
    return response


@router.get("/logout")
def logout():
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("master_token")
    return response
