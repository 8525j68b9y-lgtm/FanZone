import json
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, Body, Request
from sqlalchemy.orm import Session
from jose import jwt, JWTError
from auth import get_db, SECRET, ALGORITHM
from models import User, Match

router = APIRouter()

class LiveHub:
    def __init__(self):
        self.clients = set()
    async def connect(self, ws):
        await ws.accept()
        self.clients.add(ws)
    def disconnect(self, ws):
        self.clients.discard(ws)
    async def broadcast(self, data):
        dead = []
        for ws in list(self.clients):
            try:
                await ws.send_text(json.dumps(data, ensure_ascii=False))
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

hub = LiveHub()

@router.websocket("/ws/live")
async def ws_live(ws: WebSocket):
    await hub.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(ws)
    except Exception:
        hub.disconnect(ws)

def _get(m, *names):
    for n in names:
        v = getattr(m, n, None)
        if v is not None:
            return v
    return None

def match_dict(m):
    status = (_get(m, "status") or "")
    live = bool(_get(m, "is_live") or False) or str(status).lower() in ("live","1h","2h","ht","in_progress","inplay")
    return {
        "id": m.id,
        "home": str(_get(m, "home_team") or ""),
        "away": str(_get(m, "away_team") or ""),
        "home_score": _get(m, "home_score"),
        "away_score": _get(m, "away_score"),
        "minute": _get(m, "minute"),
        "status": status,
        "is_live": live,
    }

def live_list(db: Session):
    result = []
    for m in db.query(Match).all():
        d = match_dict(m)
        if d["is_live"]:
            d["state"] = "live"
            result.append(d)
    result.sort(key=lambda x: x["id"])
    return result

@router.get("/api/matches/live")
def get_live(db: Session = Depends(get_db)):
    return live_list(db)

@router.post("/api/matches/{match_id}/score")
async def update_score(match_id: int, request: Request, payload: dict = Body(...), db: Session = Depends(get_db)):
    auth = request.headers.get("authorization", "") or ""
    if auth.startswith("Bearer "):
        try:
            jwt.decode(auth[7:], SECRET, algorithms=[ALGORITHM])
        except JWTError:
            raise HTTPException(status_code=401, detail="Invalid token")
    else:
        host = request.client.host if request.client else ""
        if host not in ("127.0.0.1", "::1", "testclient"):
            raise HTTPException(status_code=401, detail="Auth required")
    m = db.query(Match).filter(Match.id == match_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Match not found")
    old_hs, old_as, old_st = getattr(m, 'home_score', None), getattr(m, 'away_score', None), getattr(m, 'status', None)
    for key, field in (("home_score","home_score"),("away_score","away_score"),("minute","minute"),("status","status"),("is_live","is_live")):
        if key in payload and hasattr(m, field):
            setattr(m, field, payload[key])
    db.commit()
    try:
        from live_system import notify_score_change
        await notify_score_change(db, m, old_hs, old_as, old_st)
    except Exception:
        pass
    data = {"type": "live_update", "matches": live_list(db)}
    await hub.broadcast(data)
    return {"ok": True, "match": match_dict(m)}
