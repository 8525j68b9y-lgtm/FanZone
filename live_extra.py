import json, traceback
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, Body, Request
from sqlalchemy.orm import Session
from jose import jwt, JWTError
from auth import get_db, SECRET, ALGORITHM
from models import Match
from schemas import ScoreUpdate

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
    status = str(_get(m, "status", "state") or "")
    live = bool(_get(m, "is_live") or False) or status.lower() in ("live","in_progress","1h","2h","ht")
    return {
        "id": m.id,
        "home": str(_get(m, "home_team", "team_home", "home") or ""),
        "away": str(_get(m, "away_team", "team_away", "away") or ""),
        "home_score": _get(m, "home_score", "home_goals", "score_home"),
        "away_score": _get(m, "away_score", "away_goals", "score_away"),
        "minute": _get(m, "minute"),
        "status": status,
        "is_live": live,
    }

def live_list(db: Session):
    res = []
    for m in db.query(Match).all():
        d = match_dict(m)
        if d["is_live"]:
            d["state"] = "live"
            res.append(d)
    return res

@router.get("/api/matches/live")
def get_live(db: Session = Depends(get_db)):
    return live_list(db)

@router.post("/api/matches/{match_id}/score")
async def update_score(match_id: int, request: Request, payload: ScoreUpdate, db: Session = Depends(get_db)):
    auth = request.headers.get("authorization", "") or ""
    if auth.startswith("Bearer "):
        try:
            jwt.decode(auth[7:], SECRET, algorithms=[ALGORITHM])
        except JWTError:
            raise HTTPException(status_code=401, detail="Invalid token")
    m = db.query(Match).filter(Match.id == match_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Match not found")

    old_hs = getattr(m, "home_score", None)
    old_as = getattr(m, "away_score", None)
    old_st = getattr(m, "status", None)

    data = payload.model_dump(exclude_unset=True)
    for key, field in (("home_score","home_score"),("away_score","away_score"),("minute","minute"),("status","status"),("is_live","is_live")):
        if key in data and hasattr(m, field):
            setattr(m, field, data[key])
    db.commit()
    db.refresh(m)

    try:
        from live_system import notify_score_change
        await notify_score_change(db, m, old_hs, old_as, old_st)
    except Exception:
        print("[SYSMSG ERROR]")
        traceback.print_exc()

    data = {"type": "live_update", "matches": live_list(db)}
    await hub.broadcast(data)
    return {"ok": True, "match": match_dict(m)}
