# ИС «Фитнес-клуб» (Вариант K = 3517, зачётка 09с3517)

## Запуск одной командой
```bash
docker compose up --build
```
- Веб-интерфейс: http://localhost:8000
- Swagger API: http://localhost:8000/docs
- Демо-аккаунты: `admin / admin123`, `user / user123`

## Тесты и линтер
```bash
ruff check app tests
pytest --cov=app --cov-fail-under=60
```
