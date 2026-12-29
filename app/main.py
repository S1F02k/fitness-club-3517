from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    require_admin,
    verify_password,
)
from app.config import FILTER_MAX, FILTER_MIN, REPORT_DAYS, USER_CAN_EDIT
from app.database import Base, SessionLocal, engine, get_db
from app.models import Hall, Membership, Order, Trainer, User
from app.seed import calculate_final_price, run_seed


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        run_seed(db)
    finally:
        db.close()
    yield


app = FastAPI(title="Фитнес-клуб (Вариант 3517)", lifespan=lifespan)


class AuthSchema(BaseModel):
    username: str = Field(min_length=3)
    password: str = Field(min_length=4)


class OrderCreate(BaseModel):
    membership_id: int
    trainer_id: int
    hall_id: int
    amount: float = Field(gt=0)


class OrderUpdate(BaseModel):
    amount: float | None = Field(default=None, gt=0)
    status: str | None = None


class MembershipCreate(BaseModel):
    title: str
    base_price: float = Field(gt=0)
    duration_days: int = Field(gt=0)


@app.post("/api/auth/register")
def register(data: AuthSchema, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == data.username).first():
        raise HTTPException(status_code=400, detail="Пользователь уже существует")
    user = User(username=data.username, password_hash=hash_password(data.password), role="user")
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"id": user.id, "username": user.username, "role": user.role}


@app.post("/api/auth/login")
def login(data: AuthSchema, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == data.username).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")
    return {"access_token": create_access_token(user), "role": user.role, "username": user.username}


@app.get("/api/orders")
def list_orders(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    k_range: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Order)
    if user.role != "admin":
        q = q.filter(Order.user_id == user.id)
    if k_range:
        q = q.filter(Order.amount >= FILTER_MIN, Order.amount <= FILTER_MAX)
    total = q.count()
    items = q.order_by(Order.id.desc()).offset((page - 1) * limit).limit(limit).all()
    return {"total": total, "page": page, "limit": limit, "items": items}


@app.get("/api/orders/{order_id}")
def get_order(order_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Заявка не найдена")
    if user.role != "admin" and order.user_id != user.id:
        raise HTTPException(status_code=403, detail="Нет доступа к чужой заявке")
    return order


@app.post("/api/orders", status_code=201)
def create_order(data: OrderCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    disc, final_amt = calculate_final_price(data.amount)
    order = Order(
        user_id=user.id,
        membership_id=data.membership_id,
        trainer_id=data.trainer_id,
        hall_id=data.hall_id,
        amount=data.amount,
        discount_percent=disc,
        final_amount=final_amt,
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


@app.put("/api/orders/{order_id}")
def update_order(
    order_id: int,
    data: OrderUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != "admin" and not USER_CAN_EDIT:
        raise HTTPException(
            status_code=403,
            detail="При нечётном K=3517 пользователь не может редактировать заявки",
        )
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Заявка не найдена")
    if data.amount is not None:
        disc, final_amt = calculate_final_price(data.amount)
        order.amount = data.amount
        order.discount_percent = disc
        order.final_amount = final_amt
    if data.status is not None:
        order.status = data.status
    db.commit()
    db.refresh(order)
    return order


@app.delete("/api/orders/{order_id}")
def delete_order(order_id: int, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Заявка не найдена")
    db.delete(order)
    db.commit()
    return {"deleted": order_id}


@app.get("/api/reports/k-period")
def k_period_report(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    since = datetime.now(timezone.utc) - timedelta(days=REPORT_DAYS)
    count, total_sum, avg_sum = (
        db.query(func.count(Order.id), func.sum(Order.final_amount), func.avg(Order.final_amount))
        .filter(Order.created_at >= since)
        .one()
    )
    return {
        "period_days": REPORT_DAYS,
        "orders_count": count or 0,
        "total_revenue": round(total_sum or 0.0, 2),
        "avg_check": round(avg_sum or 0.0, 2),
    }


@app.get("/api/memberships")
def list_memberships(db: Session = Depends(get_db)):
    return db.query(Membership).all()


@app.post("/api/memberships", status_code=201)
def create_membership(data: MembershipCreate, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    m = Membership(**data.model_dump())
    db.add(m)
    db.commit()
    db.refresh(m)
    return m


@app.get("/api/trainers")
def list_trainers(db: Session = Depends(get_db)):
    return db.query(Trainer).all()


@app.get("/api/halls")
def list_halls(db: Session = Depends(get_db)):
    return db.query(Hall).all()


app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def index():
    return FileResponse("static/index.html")
