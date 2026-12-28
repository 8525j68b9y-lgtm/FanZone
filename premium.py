from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from models import PremiumUser, User
from auth import get_current_user  # импорт твоей функции авторизации

router = APIRouter(prefix="/api/premium", tags=["premium"])


def is_premium(user: User) -> bool:
    """Проверка: активен ли премиум у пользователя."""
    if not user:
        return False
    p = user.premium if hasattr(user, "premium") else None
    if not p:
        return False
    return p.is_active and p.expires_at and p.expires_at > datetime.utcnow()


@router.get("/status")
def premium_status(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Статус премиума текущего пользователя."""
    p = db.query(PremiumUser).filter(PremiumUser.user_id == current_user.id).first()
    if not p or not p.is_active or p.expires_at < datetime.utcnow():
        return {"active": False}
    return {
        "active": True,
        "plan": p.plan,
        "expires_at": p.expires_at.isoformat(),
        "days_left": (p.expires_at - datetime.utcnow()).days,
    }


@router.post("/subscribe")
def subscribe(plan: str = "monthly", current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Активировать премиум.
    В реальном приложении здесь будет интеграция с Google Play Billing / Stripe.
    Пока — тестовая активация на 30 дней (monthly) или 365 дней (yearly).
    """
    if plan not in ("monthly", "yearly", "lifetime"):
        raise HTTPException(400, "Неверный план")
    
    now = datetime.utcnow()
    if plan == "monthly":
        expires = now + timedelta(days=30)
    elif plan == "yearly":
        expires = now + timedelta(days=365)
    else:
        expires = now + timedelta(days=365 * 50)  # "навсегда"
    
    p = db.query(PremiumUser).filter(PremiumUser.user_id == current_user.id).first()
    if p:
        p.plan = plan
        p.starts_at = now
        p.expires_at = expires
        p.is_active = True
    else:
        p = PremiumUser(
            user_id=current_user.id,
            plan=plan,
            starts_at=now,
            expires_at=expires,
            is_active=True,
            created_at=now,
        )
        db.add(p)
    db.commit()
    db.refresh(p)
    return {
        "ok": True,
        "plan": plan,
        "expires_at": p.expires_at.isoformat(),
    }


@router.post("/cancel")
def cancel(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Отменить премиум (не удалять, а пометить неактивным)."""
    p = db.query(PremiumUser).filter(PremiumUser.user_id == current_user.id).first()
    if not p:
        raise HTTPException(404, "Премиум не найден")
    p.is_active = False
    db.commit()
    return {"ok": True}


@router.get("/check/{user_id}")
def check_user_premium(user_id: int, db: Session = Depends(get_db)):
    """Публичная проверка: премиум ли у пользователя (для отображения бейджа)."""
    p = db.query(PremiumUser).filter(PremiumUser.user_id == user_id).first()
    active = bool(p and p.is_active and p.expires_at and p.expires_at > datetime.utcnow())
    return {"user_id": user_id, "premium": active}
