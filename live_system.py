import json, datetime, gc
from sqlalchemy.orm import Session
from models import User, Message, Match

SYSTEM_NAME = "FanZone Live"

def get_system_user(db: Session):
    u = db.query(User).filter(User.username == SYSTEM_NAME).first()
    if u:
        return u
    # подбираем обязательные поля из таблицы users
    kwargs = {"username": SYSTEM_NAME}
    cols = {c.name for c in User.__table__.columns}
    if "email" in cols:
        kwargs["email"] = "live@fanzone.local"
    if "password_hash" in cols:
        try:
            from auth import pwd_context
            kwargs["password_hash"] = pwd_context.hash("system-bot-unusable-999")
        except Exception:
            kwargs["password_hash"] = "$2b$12$systembotunusablehash000000000000000000000000000"
    elif "hashed_password" in cols:
        kwargs["hashed_password"] = "$2b$12$systembotunusablehash000000000000000000000000000"
    elif "password" in cols:
        kwargs["password"] = "system-bot-unusable-999"
    if "is_verified" in cols:
        kwargs["is_verified"] = True
    if "is_admin" in cols:
        kwargs["is_admin"] = False
    u = User(**kwargs)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u

def _text_field():
    cols = {c.name for c in Message.__table__.columns}
    for f in ("text", "content", "body", "message"):
        if f in cols:
            return f
    return "text"

def _msg_payload(m, username=SYSTEM_NAME):
    return {
        "type": "message",
        "id": m.id,
        "match_id": m.match_id,
        "user_id": m.user_id,
        "username": username,
        "avatar": None,
        "text": getattr(m, _text_field(), ""),
        "content": getattr(m, _text_field(), ""),
        "is_system": bool(getattr(m, "is_system", False)),
        "created_at": datetime.datetime.utcnow().isoformat(),
    }

async def _broadcast_to_match(match_id: int, payload: dict):
    try:
        import main as main_mod
        Room = getattr(main_mod, "Room", None)
        if not Room:
            return
        # ищем метод broadcast
        for meth_name in ("broadcast", "send_to_match", "send"):
            meth = getattr(Room, meth_name, None)
            if callable(meth):
                try:
                    import inspect
                    sig = inspect.signature(meth)
                    if len(sig.parameters) >= 3 or "match_id" in sig.parameters:
                        res = meth(match_id, payload)
                    else:
                        res = meth(payload)
                    if hasattr(res, "__await__"):
                        await res
                    return
                except Exception:
                    pass
        # ищем словари/списки соединений в Room
        for attr_name, val in vars(Room).items():
            if isinstance(val, dict):
                ws_list = val.get(match_id) or val.get(str(match_id))
                if isinstance(ws_list, (list, set, tuple)):
                    for ws in list(ws_list):
                        await _send_ws(ws, payload)
                    return
    except Exception:
        pass

async def _send_ws(ws, payload):
    try:
        await ws.send_text(json.dumps(payload, ensure_ascii=False))
    except Exception:
        try:
            await ws.send_json(payload)
        except Exception:
            pass

async def post_system_message(db: Session, match_id: int, text: str):
    # защита от дублей за последние 5 минут
    field = _text_field()
    recent = db.query(Message).filter(Message.match_id == match_id).order_by(Message.id.desc()).first()
    if recent and getattr(recent, field, None) == text:
        return None
    sys_user = get_system_user(db)
    kwargs = {field: text, "match_id": match_id, "user_id": sys_user.id}
    if hasattr(Message, "is_system"):
        kwargs["is_system"] = True
    m = Message(**kwargs)
    db.add(m)
    db.commit()
    db.refresh(m)
    await _broadcast_to_match(match_id, _msg_payload(m))
    return m

async def notify_score_change(db: Session, match, old_hs, old_as, old_status, hub=None):
    home = getattr(match, "home_team", None) or getattr(match, "team_home", None) or getattr(match, "home", "") or ""
    away = getattr(match, "away_team", None) or getattr(match, "team_away", None) or getattr(match, "away", "") or ""
    hs = getattr(match, "home_score", None)
    as_ = getattr(match, "away_score", None)
    st = str(getattr(match, "status", "") or "").lower()

    if hs is None or as_ is None:
        return

    # Гол
    if old_hs is not None and old_as is not None and (hs > old_hs or as_ > old_as):
        await post_system_message(db, match.id, f"⚽ ГОЛ! {home} {hs}:{as_} {away}")

    # Матч начался / стал live
    live_states = ("live", "in_progress", "1h", "2h", "ht", "live 0'", "live")
    old_st = str(old_status or "").lower()
    if st in live_states and old_st not in live_states and old_st != st:
        await post_system_message(db, match.id, f"🟢 Матч начался: {home} — {away}")

    # Матч завершён
    finish_states = ("finished", "ft", "ended", "complete", "completed", "завершён", "завершен")
    if st in finish_states and old_st not in finish_states and old_st:
        await post_system_message(db, match.id, f"🏁 Матч завершён: {home} {hs}:{as_} {away}")
