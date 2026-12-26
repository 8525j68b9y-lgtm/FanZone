from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from jose import jwt, JWTError
from auth import get_db, SECRET, ALGORITHM, oauth2_scheme
from models import User, Post, PostLike, PostComment, UserStreak

router = APIRouter()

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

def _post_text(p: Post):
    for f in ("content", "text", "body", "title"):
        v = getattr(p, f, None)
        if v is not None:
            return str(v)
    return ""

@router.post("/api/posts/{post_id}/like")
def toggle_post_like(post_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    existing = db.query(PostLike).filter_by(post_id=post_id, user_id=user.id).first()
    if existing:
        db.delete(existing)
        db.commit()
        liked = False
    else:
        db.add(PostLike(post_id=post_id, user_id=user.id))
        db.commit()
        liked = True
    total = db.query(PostLike).filter_by(post_id=post_id).count()
    return {"liked": liked, "likes": total}

@router.get("/api/posts/{post_id}/likes")
def get_post_likes(post_id: int, db: Session = Depends(get_db)):
    total = db.query(PostLike).filter_by(post_id=post_id).count()
    return {"likes": total}

@router.post("/api/posts/{post_id}/comments")
def add_post_comment(post_id: int, payload: dict = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    text = str(payload.get("text") or payload.get("content") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Пустой комментарий")
    if len(text) > 1000:
        raise HTTPException(status_code=400, detail="Слишком длинный комментарий")
    c = PostComment(post_id=post_id, user_id=user.id, text=text)
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"id": c.id, "post_id": post_id, "username": getattr(user, "username", "user"), "text": c.text}

@router.get("/api/posts/{post_id}/comments")
def get_post_comments(post_id: int, db: Session = Depends(get_db)):
    rows = db.query(PostComment).filter_by(post_id=post_id).order_by(PostComment.id.asc()).limit(200).all()
    res = []
    for c in rows:
        u = db.query(User).filter(User.id == c.user_id).first()
        res.append({
            "id": c.id,
            "post_id": c.post_id,
            "user_id": c.user_id,
            "username": getattr(u, "username", f"user_{c.user_id}") if u else "unknown",
            "text": c.text,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        })
    return res

def _checkin(db: Session, user: User):
    today = date.today().isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    st = db.query(UserStreak).filter_by(user_id=user.id).first()
    if not st:
        st = UserStreak(user_id=user.id, current_streak=1, longest_streak=1, reputation=5, last_active_date=today)
        db.add(st)
        db.commit()
        db.refresh(st)
        return st, True
    if st.last_active_date == today:
        return st, False
    if st.last_active_date == yesterday:
        st.current_streak = (st.current_streak or 0) + 1
    else:
        st.current_streak = 1
    if st.current_streak > (st.longest_streak or 0):
        st.longest_streak = st.current_streak
    st.reputation = (st.reputation or 0) + 5
    st.last_active_date = today
    db.commit()
    db.refresh(st)
    return st, True

@router.post("/api/streak/checkin")
def streak_checkin(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    st, updated = _checkin(db, user)
    try:
        from achievements_extra import check_user
        check_user(db, user.id)
    except Exception:
        pass
    return {
        "updated": updated,
        "current_streak": st.current_streak,
        "longest_streak": st.longest_streak,
        "reputation": st.reputation,
        "last_active_date": st.last_active_date,
    }

@router.get("/api/streak/me")
def my_streak(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    st, _ = _checkin(db, user)
    return {
        "current_streak": st.current_streak,
        "longest_streak": st.longest_streak,
        "reputation": st.reputation,
        "last_active_date": st.last_active_date,
    }

@router.get("/api/leaderboard/reputation")
def reputation_leaderboard(db: Session = Depends(get_db)):
    rows = db.query(UserStreak).order_by(UserStreak.reputation.desc()).limit(50).all()
    res = []
    for st in rows:
        u = db.query(User).filter(User.id == st.user_id).first()
        res.append({
            "user_id": st.user_id,
            "username": getattr(u, "username", f"user_{st.user_id}") if u else f"user_{st.user_id}",
            "reputation": st.reputation or 0,
            "current_streak": st.current_streak or 0,
            "longest_streak": st.longest_streak or 0,
        })
    return res
