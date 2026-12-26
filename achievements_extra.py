from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from jose import jwt, JWTError
from auth import get_db, SECRET, ALGORITHM, oauth2_scheme
import models
from models import User, Achievement, UserAchievement

router = APIRouter()

def _has(model, *names):
    cols = {c.name for c in model.__table__.columns}
    for n in names:
        if n in cols:
            return n
    return None

def _get(obj, *names, default=None):
    for n in names:
        if hasattr(obj, n):
            v = getattr(obj, n)
            if v is not None:
                return v
    return default

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(token, SECRET, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    user = db.query(User).filter(User.id == int(user_id)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user

# Набор ачивок: ключ, имя, описание, иконка
ACHIEVEMENTS = [
    ("first_message", "Первое сообщение", "Написать первое сообщение в чат", "💬"),
    ("first_prediction", "Первый прогноз", "Сделать первый прогноз на матч", "🎯"),
    ("exact_score", "Точный счёт", "Угадать точный счёт матча", "🎯🔥"),
    ("streak_7", "Неделя с FanZone", "Заходить 7 дней подряд", "🔥"),
    ("streak_30", "Месяц с FanZone", "Заходить 30 дней подряд", "🔥🔥"),
    ("first_post", "Первый пост", "Опубликовать первый пост в сообществе", "📝"),
    ("first_like", "Первый лайк", "Поставить первый лайк посту", "❤️"),
    ("reputation_100", "Уважаемый", "Набрать 100 репутации", "⭐"),
]

def _ach_name_field():
    return _has(Achievement, "code", "slug", "key", "name", "title") or "name"

def _ensure_achievements(db: Session):
    f_key = _has(Achievement, "code", "slug", "key") or _has(Achievement, "name", "title") or "name"
    created = []
    for code, name, desc, icon in ACHIEVEMENTS:
        existing = db.query(Achievement).filter(getattr(Achievement, f_key) == code).first()
        if existing:
            continue
        kwargs = {}
        cols = {c.name for c in Achievement.__table__.columns}
        if "code" in cols: kwargs["code"] = code
        if "slug" in cols: kwargs["slug"] = code
        if "key" in cols: kwargs["key"] = code
        if "name" in cols: kwargs["name"] = name
        if "title" in cols: kwargs["title"] = name
        if "description" in cols: kwargs["description"] = desc
        if "desc" in cols: kwargs["desc"] = desc
        if "icon" in cols: kwargs["icon"] = icon
        if "emoji" in cols: kwargs["emoji"] = icon
        a = Achievement(**kwargs)
        db.add(a)
        created.append(a)
    if created:
        db.commit()

def _has_achievement(db: Session, user_id: int, achievement_id: int) -> bool:
    return db.query(UserAchievement).filter(
        UserAchievement.user_id == user_id,
        UserAchievement.achievement_id == achievement_id
    ).first() is not None

def _award(db: Session, user_id: int, achievement) -> bool:
    if _has_achievement(db, user_id, achievement.id):
        return False
    kwargs = {"user_id": user_id, "achievement_id": achievement.id}
    cols = {c.name for c in UserAchievement.__table__.columns}
    for f in ("unlocked_at", "awarded_at", "created_at"):
        if f in cols:
            kwargs[f] = datetime.utcnow()
    db.add(UserAchievement(**kwargs))
    return True

def _count_messages(db, user_id):
    try:
        return db.query(models.Message).filter(models.Message.user_id == user_id).count()
    except Exception:
        return 0

def _count_predictions(db, user_id):
    try:
        return db.query(models.Prediction).filter(models.Prediction.user_id == user_id).count()
    except Exception:
        return 0

def _count_exact(db, user_id):
    try:
        return db.query(models.Prediction).filter(
            models.Prediction.user_id == user_id,
            models.Prediction.points == 3
        ).count()
    except Exception:
        return 0

def _count_posts(db, user_id):
    try:
        Post = models.Post
        f = _has(Post, "author_id", "user_id", "creator_id")
        if not f:
            return 0
        return db.query(Post).filter(getattr(Post, f) == user_id).count()
    except Exception:
        return 0

def _count_likes(db, user_id):
    try:
        return db.query(models.PostLike).filter(models.PostLike.user_id == user_id).count()
    except Exception:
        return 0

def _streak_of(db, user_id):
    try:
        st = db.query(models.UserStreak).filter_by(user_id=user_id).first()
        if not st:
            return 0, 0
        return st.current_streak or 0, st.reputation or 0
    except Exception:
        return 0, 0

def check_user(db: Session, user_id: int) -> list:
    _ensure_achievements(db)
    awarded = []
    counters = {
        "first_message": _count_messages(db, user_id) >= 1,
        "first_prediction": _count_predictions(db, user_id) >= 1,
        "exact_score": _count_exact(db, user_id) >= 1,
        "first_post": _count_posts(db, user_id) >= 1,
        "first_like": _count_likes(db, user_id) >= 1,
    }
    streak, rep = _streak_of(db, user_id)
    counters["streak_7"] = streak >= 7
    counters["streak_30"] = streak >= 30
    counters["reputation_100"] = rep >= 100

    f_code = _has(Achievement, "code", "slug", "key") or _has(Achievement, "name", "title") or "name"
    for code, name, desc, icon in ACHIEVEMENTS:
        if not counters.get(code):
            continue
        ach = db.query(Achievement).filter(getattr(Achievement, f_code) == code).first()
        if not ach:
            continue
        if _award(db, user_id, ach):
            awarded.append({"code": code, "name": name, "icon": icon})
    if awarded:
        db.commit()
    return awarded

def check_all_users(db: Session):
    _ensure_achievements(db)
    try:
        users = db.query(User).all()
    except Exception:
        return 0
    total = 0
    for u in users:
        try:
            total += len(check_user(db, u.id))
        except Exception:
            continue
    return total

@router.get("/api/achievements/me")
def my_achievements(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_user(db, user.id)
    rows = db.query(UserAchievement).filter_by(user_id=user.id).all()
    res = []
    for r in rows:
        a = db.query(Achievement).filter_by(id=r.achievement_id).first()
        if a:
            res.append({
                "code": _get(a, "code", "slug", "key", "name"),
                "name": _get(a, "name", "title", default="Achievement"),
                "description": _get(a, "description", "desc", default=""),
                "icon": _get(a, "icon", "emoji", default="🏆"),
            })
    return res

@router.get("/api/achievements")
def list_achievements(db: Session = Depends(get_db)):
    _ensure_achievements(db)
    rows = db.query(Achievement).all()
    return [
        {
            "id": a.id,
            "code": _get(a, "code", "slug", "key", "name"),
            "name": _get(a, "name", "title", default="Achievement"),
            "description": _get(a, "description", "desc", default=""),
            "icon": _get(a, "icon", "emoji", default="🏆"),
        } for a in rows
    ]

@router.post("/api/achievements/check")
def manual_check(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    awarded = check_user(db, user.id)
    return {"awarded": awarded}
