from datetime import datetime, timedelta, timezone
import random
from sqlalchemy.orm import Session
from app.auth import hash_password
from app.config import DISCOUNT_PERCENT, DISCOUNT_THRESHOLD, SEED_COUNT
from app.models import Hall, Membership, Order, Trainer, User


def calculate_final_price(amount: float) -> tuple[float, float]:
    if amount > DISCOUNT_THRESHOLD:
        discount = float(DISCOUNT_PERCENT)
        return discount, round(amount * (1 - discount / 100.0), 2)
    return 0.0, round(amount, 2)


def run_seed(db: Session, count: int = SEED_COUNT):
    if db.query(User).count() > 0:
        return

    admin = User(username="admin", password_hash=hash_password("admin123"), role="admin")
    user = User(username="user", password_hash=hash_password("user123"), role="user")
    db.add_all([admin, user])
    db.flush()

    memberships = [
        Membership(title="Базовый 1 мес", base_price=180000, duration_days=30),
        Membership(title="Оптимум 6 мес", base_price=320000, duration_days=180),
        Membership(title="VIP Годовой", base_price=450000, duration_days=365),
    ]
    trainers = [
        Trainer(full_name="Иван Сидоров", specialization="Силовой тренинг"),
        Trainer(full_name="Анна Петрова", specialization="Кроссфит"),
    ]
    halls = [
        Hall(name="Тренажёрный зал А", capacity=40),
        Hall(name="Кардио-зона Б", capacity=25),
    ]
    db.add_all(memberships + trainers + halls)
    db.flush()

    now = datetime.now(timezone.utc)
    orders_data = []
    for i in range(count):
        amt = float(random.randint(100000, 600000))
        disc, final_amt = calculate_final_price(amt)
        orders_data.append(
            {
                "user_id": user.id if i % 2 == 0 else admin.id,
                "membership_id": memberships[i % len(memberships)].id,
                "trainer_id": trainers[i % len(trainers)].id,
                "hall_id": halls[i % len(halls)].id,
                "amount": amt,
                "discount_percent": disc,
                "final_amount": final_amt,
                "status": "paid" if i % 3 == 0 else "new",
                "created_at": now - timedelta(days=random.randint(0, 4000)),
            }
        )

    db.bulk_insert_mappings(Order, orders_data)
    db.commit()
