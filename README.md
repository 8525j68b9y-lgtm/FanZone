# ⚽ FanZone

**FanZone** — платформа для футбольных болельщиков: чаты матчей, live-счёт, прогнозы, сообщества, реакции и достижения.

## Возможности
- 💬 Чат матчей (WebSocket), реакции 🔥😂💔👏, ответы и упоминания @username
- ⚽ Авто-сообщения в чат: гол, начало и конец матча
- 🔴 Live-матчи и обновление счёта
- 🎯 Прогнозы с очками и таблицей лидеров
- 👥 Сообщества: посты, лайки, комментарии
- 🏆 Достижения, серии (streak) и репутация
- 🛡️ Модерация, жалобы, баны, rate limiting
- 📱 PWA и тёмная тема

## Стек
Python 3.12, FastAPI, SQLAlchemy, WebSockets, SQLite, Alembic, Docker.

## Запуск
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
python seed.py
uvicorn main:app --reload

Сайт: http://127.0.0.1:8000
Swagger: http://127.0.0.1:8000/docs
Health: http://127.0.0.1:8000/api/health

## Лицензия
MIT
