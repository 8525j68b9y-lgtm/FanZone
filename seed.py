from datetime import datetime, timedelta
from database import SessionLocal
from models import Match, Community, Achievement


ACHIEVEMENTS = [
    ("verified",        "Подтверждённый",   "Подтвердил email",                  "✅"),
    ("first_message",   "Первое слово",      "Отправил первое сообщение в чат",   "💬"),
    ("ten_messages",    "Болтун",            "10 сообщений в чатах",              "🗣️"),
    ("first_prediction","Прогнозист",        "Сделал первый прогноз",             "🎯"),
    ("exact_3",         "Снайпер",           "3 точных прогноза",                 "🎯"),
    ("exact_10",        "Ясновидец",         "10 точных прогнозов",               "🔮"),
    ("first_vote",      "Эксперт",           "Проголосовал за лучшего игрока",    "⭐"),
    ("first_community", "Основатель",        "Создал своё сообщество",            "🏛️"),
    ("veteran",         "Ветеран",           "Неделя на сайте",                   "🎖️"),
]


STORIES = {
    ("Арсенал", "Челси"): (
        "Арсенал вырвал победу в драматичном лондонском дерби. Команды обменялись голами, "
        "но хозяева оказались точнее в концовке и дожали соперника."
    ),
    ("Ливерпуль", "Ман Сити"): (
        "Ливерпуль и Манчестер Сити разошлись миром в принципиальном противостоянии. "
        "Обе команды имели моменты, но вратари сыграли надёжно."
    ),
}


def run():
    db = SessionLocal()
    try:
        if db.query(Match).count() == 0:
            now = datetime.utcnow()
            sample = [
                ("РПЛ", "Зенит", "Спартак", 2, 1, "live", 67, now - timedelta(hours=1)),
                ("РПЛ", "ЦСКА", "Динамо", 0, 0, "live", 23, now - timedelta(minutes=30)),
                ("АПЛ", "Арсенал", "Челси", 3, 2, "finished", 90, now - timedelta(days=1)),
                ("АПЛ", "Ливерпуль", "Ман Сити", 1, 1, "finished", 90, now - timedelta(days=1)),
                ("Лига Чемпионов", "Реал", "Бавария", 0, 0, "scheduled", 0, now + timedelta(hours=5)),
            ]
            for league, h, a, hs, as_, st, minute, ko in sample:
                story = STORIES.get((h, a), "") if st == "finished" else ""
                db.add(Match(
                    league=league, home_team=h, away_team=a,
                    home_score=hs, away_score=as_, status=st,
                    minute=minute, kickoff=ko, story=story,
                ))
            db.commit()

        if db.query(Community).count() == 0:
            for name, desc in [
                ("Зенит", "Клуб болельщиков Зенита"),
                ("Спартак", "Клуб болельщиков Спартака"),
                ("АПЛ", "Английская премьер-лига"),
            ]:
                db.add(Community(name=name, description=desc))
            db.commit()

        existing_codes = {a.code for a in db.query(Achievement).all()}
        added = False
        for code, name, desc, icon in ACHIEVEMENTS:
            if code not in existing_codes:
                db.add(Achievement(code=code, name=name, description=desc, icon=icon))
                added = True
        if added:
            db.commit()
    finally:
        db.close()