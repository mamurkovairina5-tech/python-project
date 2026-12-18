from sqlalchemy import Column, Integer, String

from db import Base


# Таблица записей клиентов
class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, index=True)
    booking_id = Column(Integer, nullable=True)
    date = Column(String, nullable=False)  # дата в виде "2026-12-31"
    time = Column(String, nullable=False)  # время в виде "14:00"
    client_name = Column(String, nullable=False)
    client_last_name = Column(String, default="")
    client_phone_number = Column(String, default="")
    service = Column(String, nullable=False)
    duration_minutes = Column(Integer, default=60)
    price = Column(Integer, default=0)
    status = Column(String, default="Запланировано")


# Таблица услуг
class Service(Base):
    __tablename__ = "services"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False)
    duration_minutes = Column(Integer, default=60)
    base_price = Column(Integer, default=0)
