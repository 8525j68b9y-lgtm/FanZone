from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from jose import jwt, JWTError
from auth import get_db, SECRET, ALGORITHM, oauth2_scheme
from models import User, Message, MessageReaction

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

@router.post("/api/messages/{message_id}/react")
def toggle_reaction(message_id: int, emoji: str = Body(..., embed=True), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    msg = db.query(Message).filter(Message.id == message_id).first()
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found")
    existing = db.query(MessageReaction).filter_by(message_id=message_id, user_id=user.id, emoji=emoji).first()
    if existing:
        db.delete(existing)
        db.commit()
        return {"status": "removed", "emoji": emoji}
    db.add(MessageReaction(message_id=message_id, user_id=user.id, emoji=emoji))
    db.commit()
    return {"status": "added", "emoji": emoji}

@router.get("/api/messages/{message_id}/reactions")
def get_reactions(message_id: int, db: Session = Depends(get_db)):
    rows = db.query(MessageReaction).filter(MessageReaction.message_id == message_id).all()
    counts = {}
    for r in rows:
        counts[r.emoji] = counts.get(r.emoji, 0) + 1
    return [{"emoji": k, "count": v} for k, v in counts.items()]

@router.post("/api/messages/{message_id}/reply")
def reply_message(message_id: int, payload: dict = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    parent = db.query(Message).filter(Message.id == message_id).first()
    if not parent:
        raise HTTPException(status_code=404, detail="Parent message not found")
    text = payload.get("content") or payload.get("text") or ""
    if not text.strip():
        raise HTTPException(status_code=400, detail="Empty reply")
    kwargs = {
        "text": text,
        "user_id": user.id,
        "reply_to_id": parent.id
    }
    if hasattr(Message, "match_id") and getattr(parent, "match_id", None) is not None:
        kwargs["match_id"] = getattr(parent, "match_id")
    reply = Message(**kwargs)
    db.add(reply)
    db.commit()
    db.refresh(reply)
    return {"id": reply.id, "reply_to_id": parent.id}
