import os

K = 3517
ZACHETKA = "09с3517"
DISCOUNT_PERCENT = K % 15          # 7%
DISCOUNT_THRESHOLD = K * 100       # 351700
REPORT_DAYS = K                    # 3517
FILTER_MIN = K * 50                # 175850
FILTER_MAX = K * 150               # 527550
SEED_COUNT = K * 10                # 35170
USER_CAN_EDIT = (K % 2 == 0)       # False (нечётное K)

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@db:5432/fitness_db",
)
SECRET_KEY = os.getenv("SECRET_KEY", "super-secret-key-3517")
ALGORITHM = "HS256"
