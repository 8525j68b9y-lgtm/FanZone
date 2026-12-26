import json, datetime, traceback
from sqlalchemy.orm import Session
import models
from models import User, Message, Match

SYSTEM_NAME = "FanZone Live"

def _required_fields(model_cls):
    res = []
    for col in model_cls.__table__.columns:
        if col.primary_key:
            continue
        if not col.nullable and col.default is None and col.server_default is None:
            res.append(col)
    return res

def _val_for(col):
    t = str(col.type).upper()
    if "BOOL" in t:
        return True if "verif" in col.name else False
    if "INT" in t:
        return 0
    if "DATETIME" in t or "TIMESTAMP" in t:
        return datetime.datetime.utcnow()
    if "CHAR" in t or "TEXT" in t or "STRING" in t:
        if "email" in col.name: return "live@fanzone.local"
        if "user" in col.name or "nick" in col.name or "name" in col.name: return SYSTEM_NAME
        if "avatar" in col.name: return ""
        return ""
    return None

def get_system_user(db: Session):
    u = db.query(User).filter(User.username == SYSTEM_NAME).first()
    if u:
        return u
    kwargs = {}
    for col in User.__table__.columns:
        if col.primary_key:
            continue
        if col.name == "username":
            kwargs["username"] = SYSTEM_NAME
        elif "email" in col.name:
            kwargs["email"] = "live@fanzone.local"
        elif "pass" in col.name:
            try:
                from auth import pwd_context
                kwargs[col.name] = pwd_context.hash("system-bot-unusable-999")
            except Exception:
                kwargs[col.name] = "$2b$12$systembotunusablehash000000000000000000000000000"
        elif "verif" in col.name:
            kwargs[col.name] = True
        elif "admin" in col.name or "ban" in col.name:
            kwargs[col.name] = False
        elif not col.nullable and col.default is None and col.server_default is None:
            kwargs[col.name] = _val_for(col)
    u = User(**kwargs)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u

def _make_message(db: Session, match_id: int, text: str, sys_user: User):
    kwargs = {"match_id": match_id, "user_id": sys_user.id}
    for field in ("text", "content", "body", "message", "msg"):
        if hasattr(Message, field):
            kwargs[field] = text
    if hasattr(Message, "is_system"):
        kwargs["is_system"] = True
    if hasattr(Message, "username"):
        kwargs["username"] = SYSTEM_NAME
    if hasattr(Message, "avatar"):
        kwargs["avatar"] = ""
    if hasattr(Message, "created_at"):
        kwargs["created_at"] = datetime.datetime.utcnow()
    for col in _required_fields(Message):
        if col.name not in kwargs:
            kwargs[col.name] = _val_for(col)
    return Message(**kwargs)

def _send_payload_to_room(match_id, payload):
    try:
        import main as main_mod
        _rooms = getattr(main_mod, "rooms", None)
        if isinstance(_rooms, dict) and match_id in _rooms:
            _room = _rooms[match_id]
            for _ws in list(getattr(_room, "connections", []) or []):
                try:
                    import asyncio
                    asyncio.create_task(_ws.send_json(payload))
                except Exception:
                    pass
            return True
        import main as main_mod
        _rooms = getattr(main_mod, "rooms", None)
        if isinstance(_rooms, dict) and match_id in _rooms:
            _room = _rooms[match_id]
            _conns = getattr(_room, "connections", []) or []
            for _ws in list(_conns):
                try:
                    import asyncio
                    asyncio.create_task(_ws.send_json(payload))
                except Exception:
                    pass
            return True
        Room = getattr(main_mod, "Room", None)
        if not Room:
            return False
        # прямой метод broadcast
        for name in ("broadcast", "send_to_match", "send"):
            meth = getattr(Room, name, None)
            if callable(meth):
                try:
                    import inspect
                    params = len(inspect.signature(meth).parameters)
                    if params >= 2:
                        meth(match_id, payload)
                    else:
                        meth(payload)
                    return True
                except Exception:
                    pass
        # словари комнат
        for attr in ("rooms", "connections", "active", "clients"):
            store = getattr(Room, attr, None)
            if isinstance(store, dict):
                for key in (match_id, str(match_id)):
                    if key in store:
                        clients = store[key]
                        if hasattr(clients, "__iter__"):
                            for ws in list(clients):
                                try:
                                    import asyncio
                                    asyncio.create_task(ws.send_text(json.dumps(payload, ensure_ascii=False)))
                                except Exception:
                                    pass
                            return True
    except Exception:
        pass
    return False

async def post_system_message(db: Session, match_id: int, text: str):
    sys_user = get_system_user(db)
    m = _make_message(db, match_id, text, sys_user)
    db.add(m)
    db.commit()
    db.refresh(m)
    payload = {
        "type": "message",
        "id": m.id,
        "match_id": match_id,
        "user_id": sys_user.id,
        "username": SYSTEM_NAME,
        "avatar": "",
        "text": text,
        "content": text,
        "is_system": True,
        "created_at": datetime.datetime.utcnow().isoformat(),
    }
    _send_payload_to_room(match_id, payload)
    return m

async def notify_score_change(db: Session, match, old_hs, old_as, old_st):
    hs = getattr(match, "home_score", None)
    as_ = getattr(match, "away_score", None)
    if hs is None or as_ is None:
        return
    home = getattr(match, "home_team", None) or getattr(match, "team_home", None) or getattr(match, "home", "") or ""
    away = getattr(match, "away_team", None) or getattr(match, "team_away", None) or getattr(match, "away", "") or ""
    if old_hs is not None and old_as is not None and (hs > old_hs or as_ > old_as):
        await post_system_message(db, match.id, f"⚽ ГОЛ! {home} {hs}:{as_} {away}")
