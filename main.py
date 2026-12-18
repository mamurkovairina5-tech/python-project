from pathlib import Path

import pandas as pd
import requests
from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from api.auth import TOKEN
from api.auth import router as auth_router
from api.bookings import WORK_HOURS, get_services
from api.bookings import router as bookings_router
from api.master import router as master_router
from api.my_bookings import router as my_bookings_router
from api.ping import router as ping_router
from db import engine, get_db, init_db

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="Мастер маникюра")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")

app.include_router(ping_router)
app.include_router(auth_router)
app.include_router(bookings_router)
app.include_router(my_bookings_router)
app.include_router(master_router)

init_db()


@app.middleware("http")
async def protect_master_pages(request: Request, call_next):
    """Все адреса, которые начинаются с /master, доступны только тому, кто вошёл по паролю."""
    if request.url.path.startswith("/master"):
        if request.cookies.get("master_token") != TOKEN:
            return RedirectResponse("/login", status_code=303)
    return await call_next(request)


def get_map_url():
    """Скачивает карту Яндекса один раз и возвращает адрес картинки (или пустую строку)."""
    map_file = BASE_DIR / "static" / "img" / "map.png"
    key_file = BASE_DIR / "maps_key.txt"

    if not map_file.exists() and key_file.exists():
        params = {
            "ll": "104.284047,52.236624",
            "z": 17,
            "lang": "ru_RU",
            "apikey": key_file.read_text(encoding="utf-8").strip(),
        }
        try:
            response = requests.get("https://static-maps.yandex.ru/v1", params=params, timeout=15)
            if "image/" in response.headers.get("Content-Type", ""):
                map_file.write_bytes(response.content)
        except requests.RequestException as error:
            print("Не удалось загрузить карту:", error)

    return "/static/img/map.png" if map_file.exists() else ""


MAP_URL = get_map_url()


def get_popular_services(db, count=3):
    """Самые популярные услуги: считаем неотменённые записи через pandas."""
    services = get_services(db)
    bookings = pd.read_sql("SELECT service FROM appointments WHERE status != 'Отменено'", engine)
    counts = bookings["service"].value_counts()
    return sorted(services, key=lambda s: counts.get(s.name, 0), reverse=True)[:count]


def get_gallery_photos():
    """Имена всех фото из папки static/img/gallery."""
    gallery_dir = BASE_DIR / "static" / "img" / "gallery"
    if not gallery_dir.exists():
        return []
    return sorted(p.name for p in gallery_dir.iterdir() if p.suffix.lower() == ".png")


@app.get("/", response_class=HTMLResponse)
def index(request: Request, db: Session = Depends(get_db)):
    img_dir = BASE_DIR / "static" / "img"

    last_slot_end = int(WORK_HOURS[-1][:2]) + 2
    work_hours_text = f"{WORK_HOURS[0]}–{last_slot_end:02d}:00"

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "popular_services": get_popular_services(db),
            "master_phone": "+7 (999) 000-00-00",
            "studio_address": "Иркутск, ул. Лермонтова, 343",
            "has_master_photo": (img_dir / "master.png").exists(),
            "photo_version": int((img_dir / "master.png").stat().st_mtime) if (img_dir / "master.png").exists() else 0,
            "map_url": MAP_URL,
            "work_images": get_gallery_photos()[:3],
            "work_hours_text": work_hours_text,
        },
    )


@app.get("/gallery", response_class=HTMLResponse)
def gallery(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="gallery.html",
        context={"photos": get_gallery_photos()},
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8080)
