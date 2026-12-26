# ⚽ FanZone

Платформа для футбольных болельщиков: чаты матчей, прогнозы, сообщества и достижения.

## 🚀 Как запустить

1. Создать окружение:
   python3 -m venv venv
   source venv/bin/activate

2. Установить зависимости:
   pip install -r requirements.txt

3. Подготовить базу:
   python migrate_db.py
   python seed.py

4. Запустить сервер:
   uvicorn main:app --reload

Сайт откроется тут: http://127.0.0.1:8000