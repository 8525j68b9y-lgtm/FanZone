from logging_config import logger, setup_logging
setup_logging()
import os
from dotenv import load_dotenv
load_dotenv()
import json
import os
import secrets
import hashlib
import asyncio
import httpx
import shutil
import time
from pathlib import Path
from datetime import datetime, timedelta
from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, Query, File, UploadFile, Header
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import or_
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from jose import jwt

from database import engine, SessionLocal
from models import (
    MatchPlayer,
    Base, User, Match, Message, MessageLike, Ban, Community, Post, Report,
    Prediction, PlayerVote, Achievement, UserAchievement,
    PredictionLeague, LeagueMember, Follow, Notification,
)
from auth import get_db, hash_password, verify_password, create_token, get_current_user
from moderation import check_text
from mailer import send_code
import seed

Base.metadata.create_all(bind=engine)

AVATARS_DIR = Path("static/avatars")
AVATARS_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_AVATAR = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
}
MAX_AVATAR_SIZE = 2 * 1024 * 1024

SPORTSCORE_URL = "https://sportscore.com/api/v1/fixtures/"

# Белый список популярных лиг (как на soccer365.ru)
BAD_WORDS = (
    "youth", "u23", "u22", "u21", "u20", "u19", "u18", "u17", "u16",
    "women", " w)", "(w)", "shield", "trophy", "reserve", "b team",
    "amateur", "friendly", "northern", "southern", "non-league",
    "congo", "vodacom", "isthmian", "counties",
)

LEAGUE_TIERS = {
    "premier league": 1,
    "english premier league": 1,
    "epl": 1,
    "la liga": 1,
    "laliga": 1,
    "spanish la liga": 1,
    "serie a": 1,
    "italian serie a": 1,
    "bundesliga": 1,
    "german bundesliga": 1,
    "ligue 1": 1,
    "french ligue 1": 1,
    "champions league": 1,
    "uefa champions league": 1,

    "europa league": 2,
    "uefa europa league": 2,
    "conference league": 2,
    "uefa conference league": 2,
    "championship": 2,
    "english football league championship": 2,
    "efl championship": 2,
    "eredivisie": 2,
    "dutch eredivisie": 2,
    "primeira liga": 2,
    "portuguese primeira liga": 2,
    "russian premier league": 2,
    "premier liga": 2,
    "turkish super lig": 2,
    "super lig": 2,
    "belgian pro league": 2,
    "pro league": 2,
    "scottish premiership": 2,
    "austrian bundesliga": 2,
    "swiss super league": 2,
    "greek super league": 2,
    "danish superliga": 2,
    "norwegian eliteserien": 2,
    "swedish allsvenskan": 2,
    "polish ekstraklasa": 2,
    "czech first league": 2,
    "ukrainian premier league": 2,

    "mls": 3,
    "major league soccer": 3,
    "brasileirao": 3,
    "brasileirao serie a": 3,
    "saudi pro league": 3,
    "liga mx": 3,
    "fa cup": 3,
    "copa del rey": 3,
    "coppa italia": 3,
    "dfb-pokal": 3,
    "dfb pokal": 3,
    "coupe de france": 3,
    "efl cup": 3,
    "carabao cup": 3,
}

ALLOWED_PREFIXES = (
    "english ", "spanish ", "italian ", "german ", "french ",
    "uefa ", "european ", "dutch ", "portuguese ", "russian ",
    "turkish ", "belgian ", "scottish ", "austrian ", "swiss ",
    "greek ", "danish ", "norwegian ", "swedish ", "polish ",
    "czech ", "ukrainian ",
)


def _league_tier(league):
    lg = " ".join((league or "").lower().strip().split())
    if not lg:
        return 99
    for bad in BAD_WORDS:
        if bad in lg:
            return 99
    if lg in LEAGUE_TIERS:
        return LEAGUE_TIERS[lg]
    for prefix in ALLOWED_PREFIXES:
        if lg.startswith(prefix):
            rest = lg[len(prefix):].strip()
            if rest in LEAGUE_TIERS and LEAGUE_TIERS[rest] <= 2:
                return LEAGUE_TIERS[rest]
    return 99


def _is_top_league(league):
    return _league_tier(league) < 99



app = FastAPI(title="FanZone")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("ALLOWED_ORIGINS", "http://127.0.0.1:8000").split(","), allow_methods=["*"], allow_headers=["*"],
)


def backup_db():
    """Копирует fanzone.db в backups/ перед стартом. Хранит последние 10."""
    db_path = Path("fanzone.db")
    if not db_path.exists():
        return
    backups_dir = Path("backups")
    backups_dir.mkdir(exist_ok=True)
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    dest = backups_dir / f"fanzone_{ts}.db"
    try:
        shutil.copy2(db_path, dest)
        all_backups = sorted(backups_dir.glob("fanzone_*.db"))
        for old in all_backups[:-10]:
            try: old.unlink()
            except Exception: pass
        logger.info(f"[BACKUP] {dest.name} (всего бэкапов: {min(len(all_backups), 10)})")
    except Exception as e:
        logger.info(f"[BACKUP ERROR] {type(e).__name__}: {e}")


@app.on_event("startup")
async def startup():
    if os.getenv("SECRET_KEY") == "dev-secret-change-me":
        logger.info("[WARN] SECRET_KEY не задан — используется дефолт. НЕ для продакшена!")
    backup_db()
    seed.run()
    promote_admins()
    asyncio.create_task(periodic_sync())


def promote_admins():
    db = SessionLocal()
    try:
        names = [x.strip().lower() for x in os.getenv("ADMIN_USERNAMES", "").split(",") if x.strip()]
        changed = False
        for u in db.query(User).all():
            if u.username.lower() in names and u.role != "admin":
                u.role = "admin"
                changed = True
        if changed:
            db.commit()
            logger.info(f"[ADMIN] Повышены до админа: {names}")
    finally:
        db.close()


# ---------- репутация ----------
def reputation_details(user: User, db: Session) -> dict:
    messages = db.query(Message).filter(
        Message.user_id == user.id, Message.is_hidden == False
    ).count()
    hidden = db.query(Message).filter(
        Message.user_id == user.id, Message.is_hidden == True
    ).count()
    likes = db.query(MessageLike).join(
        Message, MessageLike.message_id == Message.id
    ).filter(
        Message.user_id == user.id, Message.is_hidden == False
    ).count()
    pred_exact = db.query(Prediction).filter(
        Prediction.user_id == user.id, Prediction.points == 3
    ).count()
    pred_outcome = db.query(Prediction).filter(
        Prediction.user_id == user.id, Prediction.points == 1
    ).count()
    bans = db.query(Ban).filter(Ban.user_id == user.id).count()
    age_weeks = 0
    if user.created_at:
        try:
            age_weeks = min(30, (datetime.utcnow() - user.created_at).days // 7)
        except TypeError:
            age_weeks = 0

    total = 10 + messages + 2 * likes + 3 * pred_exact + pred_outcome \
            - 5 * bans - 3 * hidden + age_weeks
    return {
        "start": 10, "messages": messages, "hidden_messages": hidden,
        "likes": likes, "pred_exact": pred_exact, "pred_outcome": pred_outcome,
        "bans": bans, "age_weeks": age_weeks, "total": max(0, total),
    }


def recalculate_reputation(user: User, db: Session) -> dict:
    d = reputation_details(user, db)
    rep = d["total"]
    user.reputation = rep
    if user.role != "admin":
        if rep >= 50:
            user.role = "trusted"
        elif rep >= 15:
            user.role = "active"
        else:
            user.role = "newbie"
    db.commit()
    return d


def is_user_banned(user: User, db: Session) -> bool:
    ban = db.query(Ban).filter(
        Ban.user_id == user.id,
        or_(Ban.until.is_(None), Ban.until > datetime.utcnow())
    ).first()
    return ban is not None


# ---------- уведомления ----------
def create_notification(db: Session, user_id: int, ntype: str, text: str, link: str = ""):
    """Создаёт уведомление. Для prediction-типов дедуплицирует по (user_id, type, link)."""
    if ntype in ("exact_prediction", "outcome_prediction"):
        existing = db.query(Notification).filter(
            Notification.user_id == user_id,
            Notification.type == ntype,
            Notification.link == link,
        ).first()
        if existing:
            return None
    n = Notification(user_id=user_id, type=ntype, text=text, link=link)
    db.add(n)
    return n


# ---------- синхронизация ----------
def _pick(d: dict, *keys, default=None):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default


def parse_minute(m: dict) -> int:
    import re as _re
    lm = _pick(m, "live_minute", "minute")
    if lm is not None:
        s = str(lm).strip().upper()
        if s in ("HT", "HALFTIME", "HALF TIME", "HALF-TIME", "BREAK"):
            return 45
        if "+" in s:
            left, right = s.split("+", 1)
            base = int(left) if left.strip().isdigit() else 0
            extra_digits = ""
            for ch in right:
                if ch.isdigit():
                    extra_digits += ch
                else:
                    break
            extra = int(extra_digits) if extra_digits else 0
            if base > 0:
                return base + extra
        else:
            digits = ""
            for ch in s:
                if ch.isdigit():
                    digits += ch
                else:
                    break
            if digits:
                try:
                    return int(digits)
                except Exception:
                    pass
    st = str(_pick(m, "status_text", "status", default="")).upper()
    if "HT" in st or "HALF" in st or "BREAK" in st:
        return 45
    m2 = _re.search(r"(\d+)", st)
    if m2 and ("'" in st or "′" in st or "MIN" in st):
        try:
            return int(m2.group(1))
        except Exception:
            pass
    return 0


def detect_status(m: dict) -> str:
    raw = str(_pick(m, "status", default="")).lower()
    txt = str(_pick(m, "status_text", default="")).lower()
    
    # Защита от зависшего LIVE: 
    # 1. Если минута > 120 (овертайм/пенальти) -> finished
    # 2. Если kickoff был > 3 часов назад -> finished
    lm = _pick(m, "live_minute", "minute")
    if lm is not None:
        s = str(lm).strip().upper()
        # Парсим минуту (90+, 120+3, PEN, AET...)
        base_min = 0
        try:
            if '+' in s:
                base_min = int(s.split('+')[0])
            elif s.isdigit():
                base_min = int(s)
            elif s in ('PEN', 'AET', 'SO'):
                base_min = 120
        except Exception:
            pass
            
        if base_min > 120:
            return "finished"
            
    raw_time = _pick(m, "time", "date", "start_time", "kickoff", "start")
    if raw_time:
        try:
            ko = datetime.fromisoformat(str(raw_time).replace("Z", "+00:00"))
            now_ref = datetime.now(ko.tzinfo) if ko.tzinfo else datetime.utcnow()
            if (now_ref - ko).total_seconds() > 3 * 3600:
                return "finished"
        except Exception:
            pass
    if raw in ("finished", "ft", "fulltime", "full_time", "ended", "afterpenalties") \
       or "finished" in txt or txt in ("ft", "aet", "завершён", "завершен", "окончен"):
        return "finished"
    if raw in ("live", "inplay", "in_play") or _pick(m, "live_minute") is not None \
       or "'" in txt or "live" in txt or "перерыв" in txt:
        raw_time = _pick(m, "time", "date", "start_time", "kickoff", "start")
        if raw_time:
            try:
                ko = datetime.fromisoformat(str(raw_time).replace("Z", "+00:00"))
                now_ref = datetime.now(ko.tzinfo) if ko.tzinfo else datetime.utcnow()
                if ko > now_ref:
                    return "scheduled"
            except Exception:
                pass
        return "live"
    return "scheduled"


def make_story(home: str, away: str, hs: int, as_: int) -> str:
    total = hs + as_
    diff = abs(hs - as_)
    if hs == as_:
        if total == 0:
            return f"{home} и {away} разошлись миром — {hs}:{as_}. Матч вышел сухим и осторожным."
        if total <= 2:
            return f"{home} и {away} обменялись голами — итоговая ничья {hs}:{as_}."
        return f"{home} и {away} выдали результативную ничью {hs}:{as_} — команды не уступали друг другу."
    if hs > as_:
        winner, loser, win, lose = home, away, hs, as_
    else:
        winner, loser, win, lose = away, home, as_, hs
    if diff >= 3:
        return f"{winner} уверенно разобрался с {loser} — {win}:{lose}."
    if diff == 2:
        return f"{winner} обыграл {loser} с комфортным преимуществом {win}:{lose}."
    if total >= 5:
        return f"{winner} вырвал победу у {loser} в результативном матче — {win}:{lose}."
    return f"{winner} минимально переиграл {loser} — {win}:{lose}."


async def sync_matches():
    async def _fetch(client, params):
        try:
            r = await client.get(SPORTSCORE_URL, params=params)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            logger.info(f"[SYNC] {params.get('status','all')} fetch error: {type(e).__name__}: {e!r}")
            return []
        payload = data
        if isinstance(data, dict) and isinstance(data.get("data"), dict):
            payload = data["data"]
        if isinstance(payload, dict):
            for key in ("fixtures", "matches", "events", "games", "results"):
                if isinstance(payload.get(key), list):
                    return payload[key]
        elif isinstance(payload, list):
            return payload
        return []

    import datetime as _dt
    _now = _dt.datetime.now(_dt.timezone.utc)
    _yesterday = (_now - _dt.timedelta(days=1)).strftime("%Y-%m-%d")
    _today = _now.strftime("%Y-%m-%d")
    _tomorrow = (_now + _dt.timedelta(days=1)).strftime("%Y-%m-%d")
    _day_after = (_now + _dt.timedelta(days=2)).strftime("%Y-%m-%d")

    async with httpx.AsyncClient(timeout=30, headers={"User-Agent": "FanZone/1.0"}) as client:
        live = await _fetch(client, {"sport": "football", "status": "live", "limit": 100})
        tomorrow_m = await _fetch(client, {"sport": "football", "limit": 200, "date": _tomorrow})
        day_after_m = await _fetch(client, {"sport": "football", "limit": 200, "date": _day_after})
        today_m = await _fetch(client, {"sport": "football", "limit": 50, "date": _today})
        if not today_m:
            today_m = await _fetch(client, {"sport": "football", "limit": 25, "date": _today})
        if not today_m:
            today_m = await _fetch(client, {"sport": "football", "limit": 10, "date": _today})
        base = []
        yesterday_m = await _fetch(client, {"sport": "football", "limit": 50, "date": _yesterday})
        if not yesterday_m:
            yesterday_m = await _fetch(client, {"sport": "football", "limit": 25, "date": _yesterday})

    # Объединяем: base, yesterday, today, tomorrow, live (live перезаписывает)
    combined = {}
    for src in (base, yesterday_m, today_m, tomorrow_m, day_after_m, live):
        for m in src:
            if not isinstance(m, dict):
                continue
            key = (str(m.get("home") or ""), str(m.get("away") or ""), str(m.get("time") or ""))
            combined[key] = m

    matches = list(combined.values())
    logger.info(f"[SYNC] live:{len(live)} today:{len(today_m)} yest:{len(yesterday_m)} tmr:{len(tomorrow_m)} day_after:{len(day_after_m)} combined:{len(matches)}")

    payload = {"matches": matches}
    # далее — существующая логика (она ожидает matches)

    if not isinstance(matches, list) or not matches:
        keys = list(payload.keys()) if isinstance(payload, dict) else type(payload).__name__
        logger.info(f"[SYNC] список матчей пуст. Ключи ответа: {keys}")
        return

    db = SessionLocal()
    added = updated = skipped = 0
    seen_ids = set()
    try:
        for m in matches:
            if not isinstance(m, dict):
                continue
            home = str(_pick(m, "home", "home_name", "homeTeam", "team1", "team_home", default="")).strip()
            away = str(_pick(m, "away", "away_name", "awayTeam", "team2", "team_away", default="")).strip()
            if not home or not away:
                continue

            league = str(_pick(m, "competition", "league", "tournament", "competition_name", default="")).strip()

            mid = _pick(m, "id", "match_id", "uuid")
            raw_time = _pick(m, "time", "date", "start_time", "kickoff", "start")
            kickoff = None
            if raw_time:
                try:
                    kickoff = datetime.fromisoformat(str(raw_time).replace("Z", "+00:00"))
                except Exception:
                    kickoff = None

            external_id = str(mid) if mid is not None else f"{home}_{away}_{raw_time}"

            if external_id in seen_ids:
                skipped += 1
                continue
            seen_ids.add(external_id)

            hs_raw = _pick(m, "home_score", "score_home", "homeScore", default=0)
            as_raw = _pick(m, "away_score", "score_away", "awayScore", default=0)
            try:
                home_score = int(hs_raw) if hs_raw not in (None, "") else 0
            except Exception:
                home_score = 0
            try:
                away_score = int(as_raw) if as_raw not in (None, "") else 0
            except Exception:
                away_score = 0

            status = detect_status(m)
            minute = parse_minute(m) if status == "live" else 0
            home_logo = str(_pick(m, "home_logo", "homeLogo", "logo_home", "home_team_logo", "team_home_logo", "homeTeamLogo", default="") or "")
            away_logo = str(_pick(m, "away_logo", "awayLogo", "logo_away", "away_team_logo", "team_away_logo", "awayTeamLogo", default="") or "")

            existing = db.query(Match).filter(Match.external_id == external_id).first()
            if existing:
                existing.league = league or existing.league
                existing.home_team = home
                existing.away_team = away
                existing.home_score = home_score
                existing.away_score = away_score
                existing.status = status
                existing.minute = minute
                if home_logo: existing.home_logo = home_logo
                if away_logo: existing.away_logo = away_logo
                if kickoff:
                    existing.kickoff = kickoff
                if status == "finished" and not existing.story:
                    existing.story = make_story(home, away, home_score, away_score)
                updated += 1
            else:
                story = make_story(home, away, home_score, away_score) if status == "finished" else ""
                db.add(Match(
                    external_id=external_id, league=league,
                    home_team=home, away_team=away,
                    home_logo=home_logo, away_logo=away_logo,
                    home_score=home_score, away_score=away_score,
                    status=status, minute=minute,
                    kickoff=kickoff, story=story,
                ))
                added += 1
            
            # Сохраняем составы (lineups)
            home_lineup = m.get('home_lineup') or m.get('home_lineups') or []
            away_lineup = m.get('away_lineup') or m.get('away_lineups') or []
            
            # Удаляем старые составы для этого матча
            db.query(MatchPlayer).filter(MatchPlayer.match_id == existing.id if existing else MatchPlayer.match_id == Match.id).delete()
            
            for player in home_lineup:
                if isinstance(player, dict):
                    db.add(MatchPlayer(
                        match_id=existing.id if existing else Match.id,
                        player_name=player.get('name', ''),
                        player_number=player.get('number'),
                        position=player.get('position'),
                        team='home',
                        is_lineup=True
                    ))
            
            for player in away_lineup:
                if isinstance(player, dict):
                    db.add(MatchPlayer(
                        match_id=existing.id if existing else Match.id,
                        player_name=player.get('name', ''),
                        player_number=player.get('number'),
                        position=player.get('position'),
                        team='away',
                        is_lineup=True
                    ))
        db.commit()

        if added + updated > 0:
            demo_matches = db.query(Match).filter(Match.external_id.is_(None)).all()
            removed = 0
            for dm in demo_matches:
                has_data = (
                    db.query(Message).filter(Message.match_id == dm.id).first() or
                    db.query(Prediction).filter(Prediction.match_id == dm.id).first() or
                    db.query(PlayerVote).filter(PlayerVote.match_id == dm.id).first()
                )
                if not has_data:
                    db.delete(dm)
                    removed += 1
            if removed:
                db.commit()
                logger.info(f"[SYNC] удалено демо-матчей без активности: {removed}")

        logger.info(f"[SYNC] получено: {len(matches)}; добавлено: {added}; обновлено: {updated}; пропущено дублей: {skipped}")
    finally:
        db.close()


async def periodic_sync():
    while True:
        try:
            await sync_matches()
        except Exception as e:
            logger.info(f"[SYNC ERROR] {type(e).__name__}: {e}")
        await asyncio.sleep(120)


@app.get("/api/debug/sync")
async def debug_sync():
    try:
        async with httpx.AsyncClient(timeout=15, headers={"User-Agent": "FanZone/1.0"}) as client:
            r = await client.get(SPORTSCORE_URL, params={"sport": "football", "limit": 5, "src": "fanzone"})
            return {"status_code": r.status_code, "url": str(r.url), "preview": r.text[:3000]}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


# ---------- схемы ----------
class RegisterIn(BaseModel):
    username: str
    email: str
    password: str
    favorite_club: Optional[str] = ""


class LoginIn(BaseModel):
    username: str
    password: str


class VerifyIn(BaseModel):
    code: str


class PostIn(BaseModel):
    title: str
    body: str = ""


class ReportIn(BaseModel):
    reason: str = ""


class PredictionIn(BaseModel):
    home_score: int
    away_score: int


class VoteIn(BaseModel):
    player_name: str


class BanIn(BaseModel):
    days: Optional[int] = None
    reason: str = ""


class LeagueIn(BaseModel):
    name: str


class JoinLeagueIn(BaseModel):
    code: str


# ---------- вспомогательное ----------
def gen_code() -> str:
    return f"{secrets.randbelow(1000000):06d}"


def gen_league_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(6))


def gravatar_url(email: str) -> str:
    if not email:
        return ""
    h = hashlib.md5(email.strip().lower().encode()).hexdigest()
    return f"https://www.gravatar.com/avatar/{h}?d=identicon&s=200"


def user_avatar(u: User) -> str:
    if u.avatar_url:
        return u.avatar_url
    return gravatar_url(u.email)


def serialize_user(u: User):
    return {
        "id": u.id, "username": u.username, "email": u.email,
        "avatar_url": user_avatar(u),
        "favorite_club": u.favorite_club,
        "reputation": u.reputation, "role": u.role,
        "bio": u.bio or "",
        "spoiler_free": bool(u.spoiler_free),
        "is_verified": bool(u.is_verified),
    }


def get_current_user_optional(authorization: Optional[str] = Header(None),
                               db: Session = Depends(get_db)) -> Optional[User]:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        return None
    try:
        payload = jwt.decode(token, os.getenv("SECRET_KEY"),
                             algorithms=["HS256"])
        user_id = int(payload["sub"])
    except Exception:
        return None
    return db.query(User).get(user_id)


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Только для модераторов")
    return user


def check_achievements(user: User, db: Session):
    got_ids = {
        ua.achievement_id
        for ua in db.query(UserAchievement).filter(UserAchievement.user_id == user.id).all()
    }
    all_ach = {a.code: a for a in db.query(Achievement).all()}
    new_ones = []

    def grant(code):
        a = all_ach.get(code)
        if a and a.id not in got_ids:
            db.add(UserAchievement(user_id=user.id, achievement_id=a.id))
            got_ids.add(a.id)
            new_ones.append({
                "code": a.code, "name": a.name,
                "description": a.description, "icon": a.icon,
            })

    msg_count = db.query(Message).filter(
        Message.user_id == user.id, Message.is_hidden == False
    ).count()
    pred_count = db.query(Prediction).filter(Prediction.user_id == user.id).count()
    exact_count = db.query(Prediction).filter(
        Prediction.user_id == user.id, Prediction.points == 3
    ).count()
    vote_count = db.query(PlayerVote).filter(PlayerVote.user_id == user.id).count()
    comm_count = db.query(Community).filter(Community.created_by == user.id).count()

    if user.is_verified:
        grant("verified")
    if msg_count >= 1:
        grant("first_message")
    if msg_count >= 10:
        grant("ten_messages")
    if pred_count >= 1:
        grant("first_prediction")
    if exact_count >= 3:
        grant("exact_3")
    if exact_count >= 10:
        grant("exact_10")
    if vote_count >= 1:
        grant("first_vote")
    if comm_count >= 1:
        grant("first_community")

    if user.created_at:
        try:
            if (datetime.utcnow() - user.created_at).days >= 7:
                grant("veteran")
        except TypeError:
            pass

    if new_ones:
        db.commit()
    return new_ones


def settle_predictions(db: Session):
    finished = db.query(Match).filter(Match.status == "finished").all()
    changed = False
    for m in finished:
        preds = db.query(Prediction).filter(
            Prediction.match_id == m.id, Prediction.scored == False
        ).all()
        if not preds:
            continue
        changed = True
        for p in preds:
            if p.home_score == m.home_score and p.away_score == m.away_score:
                pts = 3
            else:
                def outcome(a, b):
                    if a > b: return 1
                    if a < b: return -1
                    return 0
                if outcome(p.home_score, p.away_score) == outcome(m.home_score, m.away_score):
                    pts = 1
                else:
                    pts = 0
            p.points = pts
            p.scored = True

            if pts == 3:
                create_notification(
                    db, p.user_id, "exact_prediction",
                    f"🎯 Точный прогноз! {m.home_team} {m.home_score}:{m.away_score} {m.away_team} (+3 к репутации)",
                    f"#match-{m.id}"
                )
            elif pts == 1:
                create_notification(
                    db, p.user_id, "outcome_prediction",
                    f"✅ Верный исход! {m.home_team} {m.home_score}:{m.away_score} {m.away_team} (+1 к репутации)",
                    f"#match-{m.id}"
                )
    if changed:
        db.commit()


# ---------- авторизация ----------
@app.post("/api/register")
def register(data: RegisterIn, db: Session = Depends(get_db)):
    username = data.username.strip()
    email = data.email.strip().lower()
    if not username:
        raise HTTPException(400, "Имя обязательно")
    if "@" not in email or "." not in email:
        raise HTTPException(400, "Некорректный email")
    if len(data.password) < 6:
        raise HTTPException(400, "Пароль минимум 6 символов")
    if db.query(User).filter(User.username == username).first():
        raise HTTPException(400, "Имя уже занято")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(400, "Этот email уже зарегистрирован")

    code = gen_code()
    u = User(
        username=username, email=email,
        password_hash=hash_password(data.password),
        favorite_club=data.favorite_club or "",
        can_chat_after=datetime.utcnow() + timedelta(hours=72),
        reputation=10, role="newbie",
        is_verified=False,
        verification_code=code,
        code_expires_at=datetime.utcnow() + timedelta(minutes=10),
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    send_code(email, code)
    return {"token": create_token(u.id), "user": serialize_user(u)}


@app.post("/api/login")
def login(data: LoginIn, db: Session = Depends(get_db)):
    u = db.query(User).filter(User.username == data.username).first()
    if not u or not verify_password(data.password, u.password_hash):
        raise HTTPException(400, "Неверные данные")
    return {"token": create_token(u.id), "user": serialize_user(u)}


@app.get("/api/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    recalculate_reputation(user, db)
    out = serialize_user(user)
    out["can_chat_after"] = user.can_chat_after.isoformat() if user.can_chat_after else None
    out["is_banned"] = is_user_banned(user, db)
    return out


@app.post("/api/verify-email")
def verify_email(data: VerifyIn, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    if user.is_verified:
        return {"ok": True, "message": "Уже подтверждён", "new_achievements": []}
    if not user.verification_code or not user.code_expires_at:
        raise HTTPException(400, "Код не запрашивался")
    if datetime.utcnow() > user.code_expires_at:
        raise HTTPException(400, "Код истёк, запросите новый")
    if data.code.strip() != user.verification_code:
        raise HTTPException(400, "Неверный код")
    user.is_verified = True
    user.verification_code = None
    user.code_expires_at = None
    user.can_chat_after = None
    db.commit()
    new_ach = check_achievements(user, db)
    recalculate_reputation(user, db)
    return {"ok": True, "message": "Email подтверждён", "new_achievements": new_ach}


@app.post("/api/me/resend-code")
def resend_code(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.is_verified:
        raise HTTPException(400, "Email уже подтверждён")
    if not user.email:
        raise HTTPException(400, "Нет email")
    code = gen_code()
    user.verification_code = code
    user.code_expires_at = datetime.utcnow() + timedelta(minutes=10)
    db.commit()
    send_code(user.email, code)
    return {"ok": True, "message": "Код отправлен повторно"}


@app.post("/api/me/avatar")
async def upload_avatar(file: UploadFile = File(...),
                        user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    ctype = (file.content_type or "").lower()
    if ctype not in ALLOWED_AVATAR:
        raise HTTPException(400, "Разрешены только JPG, PNG, WEBP или GIF")
    data = await file.read()
    if len(data) == 0:
        raise HTTPException(400, "Пустой файл")
    if len(data) > MAX_AVATAR_SIZE:
        raise HTTPException(400, "Файл больше 2 МБ")
    if user.avatar_url and user.avatar_url.startswith("/avatars/"):
        old = Path("static") / user.avatar_url.lstrip("/")
        try: old.unlink()
        except Exception: pass
    ext = ALLOWED_AVATAR[ctype]
    fname = f"user_{user.id}.{ext}"
    (AVATARS_DIR / fname).write_bytes(data)
    user.avatar_url = f"/avatars/{fname}"
    db.commit()
    return {"avatar_url": user.avatar_url}


@app.delete("/api/me/avatar")
def delete_avatar(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.avatar_url and user.avatar_url.startswith("/avatars/"):
        old = Path("static") / user.avatar_url.lstrip("/")
        try: old.unlink()
        except Exception: pass
    user.avatar_url = ""
    db.commit()
    return {"ok": True, "avatar_url": user_avatar(user)}


@app.post("/api/me/spoiler")
def toggle_spoiler(data: dict, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    user.spoiler_free = bool(data.get("enabled", False))
    db.commit()
    return {"spoiler_free": user.spoiler_free}


@app.post("/api/me/bio")
def update_bio(data: dict, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    bio = (data.get("bio") or "").strip()
    if len(bio) > 300:
        raise HTTPException(400, "Описание слишком длинное (макс. 300 символов)")
    user.bio = bio
    db.commit()
    return {"bio": user.bio}


# ---------- подписки ----------
@app.post("/api/users/{user_id}/follow")
def toggle_follow(user_id: int, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    if user_id == user.id:
        raise HTTPException(400, "Нельзя подписаться на себя")
    if is_user_banned(user, db):
        raise HTTPException(403, "Вы забанены")
    target = db.query(User).get(user_id)
    if not target:
        raise HTTPException(404, "Пользователь не найден")
    existing = db.query(Follow).filter(
        Follow.follower_id == user.id,
        Follow.following_id == user_id
    ).first()
    if existing:
        db.delete(existing)
        db.commit()
        return {"following": False}
    db.add(Follow(follower_id=user.id, following_id=user_id))
    db.commit()
    create_notification(
        db, user_id, "follow",
        f"👥 {user.username} подписался на ваш профиль",
        f"#user/{user.id}"
    )
    db.commit()
    return {"following": True}


@app.get("/api/users/{user_id}/follow-info")
def follow_info(user_id: int,
                user: Optional[User] = Depends(get_current_user_optional),
                db: Session = Depends(get_db)):
    target = db.query(User).get(user_id)
    if not target:
        raise HTTPException(404, "Пользователь не найден")
    followers_count = db.query(Follow).filter(Follow.following_id == user_id).count()
    following_count = db.query(Follow).filter(Follow.follower_id == user_id).count()
    is_following = False
    is_self = False
    if user:
        is_following = db.query(Follow).filter(
            Follow.follower_id == user.id,
            Follow.following_id == user_id
        ).first() is not None
        is_self = (user.id == user_id)
    return {
        "followers_count": followers_count,
        "following_count": following_count,
        "is_following": is_following,
        "is_self": is_self,
    }


@app.get("/api/me/following")
def my_following(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Follow).filter(Follow.follower_id == user.id).all()
    out = []
    for r in rows:
        u = db.query(User).get(r.following_id)
        if u:
            out.append({
                "id": u.id, "username": u.username,
                "avatar_url": user_avatar(u),
                "reputation": u.reputation, "role": u.role,
            })
    return out


@app.get("/api/feed")
def feed(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    settle_predictions(db)
    following_ids = [r.following_id for r in db.query(Follow).filter(
        Follow.follower_id == user.id).all()]
    if not following_ids:
        return []
    rows = db.query(Prediction).filter(
        Prediction.user_id.in_(following_ids),
        Prediction.scored == True
    ).order_by(Prediction.id.desc()).limit(50).all()
    out = []
    for p in rows:
        u = db.query(User).get(p.user_id)
        m = db.query(Match).get(p.match_id)
        if not u or not m:
            continue
        out.append({
            "id": p.id,
            "user_id": u.id, "username": u.username,
            "avatar_url": user_avatar(u),
            "match_id": m.id,
            "home_team": m.home_team, "away_team": m.away_team,
            "home_score": m.home_score, "away_score": m.away_score,
            "pred_home": p.home_score, "pred_away": p.away_score,
            "points": p.points,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        })
    return out


# ---------- уведомления ----------
@app.get("/api/notifications")
def list_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Notification).filter(
        Notification.user_id == user.id
    ).order_by(Notification.is_read.asc(), Notification.id.desc()).limit(100).all()
    unread = db.query(Notification).filter(
        Notification.user_id == user.id, Notification.is_read == False
    ).count()
    return {
        "unread": unread,
        "items": [{
            "id": n.id, "type": n.type, "text": n.text,
            "link": n.link, "is_read": bool(n.is_read),
            "created_at": n.created_at.isoformat() if n.created_at else None,
        } for n in rows],
    }


@app.post("/api/notifications/{nid}/read")
def read_notification(nid: int, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    n = db.query(Notification).get(nid)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Уведомление не найдено")
    n.is_read = True
    db.commit()
    return {"ok": True}


@app.post("/api/notifications/read-all")
def read_all_notifications(user: User = Depends(get_current_user),
                           db: Session = Depends(get_db)):
    db.query(Notification).filter(
        Notification.user_id == user.id, Notification.is_read == False
    ).update({"is_read": True})
    db.commit()
    return {"ok": True}


# ---------- матчи ----------
def serialize_match(m: Match):
    return {
        "id": m.id, "league": m.league,
        "home_team": m.home_team, "away_team": m.away_team,
        "home_logo": m.home_logo or "",
        "away_logo": m.away_logo or "",
        "home_score": m.home_score, "away_score": m.away_score,
        "status": m.status, "minute": m.minute,
        "kickoff": m.kickoff.isoformat() if m.kickoff else None,
        "story": m.story or "",
        "is_top": _is_top_league(m.league),
        "tier": _league_tier(m.league),
    }


@app.get("/api/matches")
def list_matches(limit: int = Query(800, le=2000), date: str = Query(None), search: str = Query(None), db: Session = Depends(get_db)):
    settle_predictions(db)
    rows = db.query(Match).all()
    
    # Фильтр по дате (YYYY-MM-DD)
    if date:
        try:
            target_date = datetime.strptime(date, "%Y-%m-%d").date()
            filtered = []
            for m in rows:
                if m.kickoff:
                    ko = m.kickoff.date() if hasattr(m.kickoff, 'date') else m.kickoff
                    if ko == target_date:
                        filtered.append(m)
            rows = filtered
        except Exception:
            pass
            
    # Поиск по тексту (команда или лига)
    if search:
        s = search.lower()
        rows = [m for m in rows if s in (m.home_team or '').lower() or s in (m.away_team or '').lower() or s in (m.league or '').lower()]

    def _sort_key(m):
        tier = _league_tier(m.league)
        order = {"live": 0, "scheduled": 1, "finished": 2}.get(m.status, 3)
        if m.status == "scheduled":
            ko = m.kickoff.timestamp() if m.kickoff else float("inf")
        elif m.status == "finished":
            ko = -(m.kickoff.timestamp() if m.kickoff else 0)
        else:
            ko = 0
        return (tier, order, ko)
    rows = sorted(rows, key=_sort_key)[:limit]
    return [serialize_match(m) for m in rows]


@app.get("/api/matches/{match_id}")
def get_match(match_id: int, db: Session = Depends(get_db)):
    m = db.query(Match).get(match_id)
    if not m:
        raise HTTPException(404, "Матч не найден")
    return serialize_match(m)



def _match_stats_dict(m, db):
    from models import MatchStats
    s = db.query(MatchStats).filter(MatchStats.match_id == m.id).first()
    if not s:
        return {"available": False, "shots_home": 0, "shots_away": 0, "shots_on_target_home": 0, "shots_on_target_away": 0, "possession_home": 0, "possession_away": 0, "corners_home": 0, "corners_away": 0, "yellow_home": 0, "yellow_away": 0, "red_home": 0, "red_away": 0}
    return {"available": True, "shots_home": s.shots_home or 0, "shots_away": s.shots_away or 0, "shots_on_target_home": s.shots_on_target_home or 0, "shots_on_target_away": s.shots_on_target_away or 0, "possession_home": s.possession_home or 0, "possession_away": s.possession_away or 0, "corners_home": s.corners_home or 0, "corners_away": s.corners_away or 0, "yellow_home": s.yellow_home or 0, "yellow_away": s.yellow_away or 0, "red_home": s.red_home or 0, "red_away": s.red_away or 0}

@app.get("/api/matches/{match_id}/stats")
def match_stats(match_id: int, db: Session = Depends(get_db)):
    m = db.query(Match).get(match_id)
    if not m:
        raise HTTPException(404, "Матч не найден")

    def form(team: str, n=5):
        rows = db.query(Match).filter(
            Match.status == "finished",
            or_(Match.home_team == team, Match.away_team == team)
        ).order_by(Match.kickoff.desc()).limit(n).all()
        out = []
        gf_sum = ga_sum = btts = 0
        for r in rows:
            if r.home_team == team:
                gf, ga, opp = r.home_score, r.away_score, r.away_team
                is_home = True
            else:
                gf, ga, opp = r.away_score, r.home_score, r.home_team
                is_home = False
            gf_sum += gf; ga_sum += ga
            if gf > 0 and ga > 0:
                btts += 1
            if gf > ga: res = "W"
            elif gf < ga: res = "L"
            else: res = "D"
            out.append({
                "id": r.id, "opponent": opp, "gf": gf, "ga": ga,
                "result": res, "is_home": is_home,
                "date": r.kickoff.isoformat() if r.kickoff else None,
            })
        played = len(out)
        summary = {
            "played": played,
            "wins": sum(1 for x in out if x["result"] == "W"),
            "draws": sum(1 for x in out if x["result"] == "D"),
            "losses": sum(1 for x in out if x["result"] == "L"),
            "avg_gf": round(gf_sum / played, 2) if played else 0,
            "avg_ga": round(ga_sum / played, 2) if played else 0,
            "btts_count": btts,
            "btts_percent": round(100 * btts / played) if played else 0,
        }
        return {"matches": out, "summary": summary}

    def h2h(home: str, away: str, n=10):
        rows = db.query(Match).filter(
            Match.status == "finished",
            or_(
                (Match.home_team == home) & (Match.away_team == away),
                (Match.home_team == away) & (Match.away_team == home),
            )
        ).order_by(Match.kickoff.desc()).limit(n).all()
        items = []
        home_wins = away_wins = draws = btts = 0
        total_goals = 0
        for r in rows:
            total = r.home_score + r.away_score
            total_goals += total
            if r.home_score > 0 and r.away_score > 0:
                btts += 1
            if r.home_score > r.away_score:
                winner = r.home_team
            elif r.home_score < r.away_score:
                winner = r.away_team
            else:
                winner = None
            if winner == home: home_wins += 1
            elif winner == away: away_wins += 1
            else: draws += 1
            items.append({
                "id": r.id, "home_team": r.home_team, "away_team": r.away_team,
                "home_score": r.home_score, "away_score": r.away_score,
                "total_goals": total,
                "btts": bool(r.home_score > 0 and r.away_score > 0),
                "date": r.kickoff.isoformat() if r.kickoff else None,
            })
        played = len(items)
        summary = {
            "played": played,
            "home_wins": home_wins,
            "away_wins": away_wins,
            "draws": draws,
            "avg_total_goals": round(total_goals / played, 2) if played else 0,
            "btts_count": btts,
            "btts_percent": round(100 * btts / played) if played else 0,
        }
        return {"matches": items, "summary": summary}

    def league_table(league: str):
        if not league:
            return []
        rows = db.query(Match).filter(
            Match.status == "finished", Match.league == league,
        ).all()
        stats = {}
        for r in rows:
            for team, gf, ga in [
                (r.home_team, r.home_score, r.away_score),
                (r.away_team, r.away_score, r.home_score),
            ]:
                s = stats.setdefault(team, {
                    "team": team, "played": 0, "w": 0, "d": 0, "l": 0,
                    "gf": 0, "ga": 0, "pts": 0,
                })
                s["played"] += 1
                s["gf"] += gf
                s["ga"] += ga
                if gf > ga:
                    s["w"] += 1; s["pts"] += 3
                elif gf < ga:
                    s["l"] += 1
                else:
                    s["d"] += 1; s["pts"] += 1
        table = sorted(stats.values(),
                       key=lambda x: (-x["pts"], -(x["gf"] - x["ga"]), -x["gf"]))
        for i, t in enumerate(table):
            t["position"] = i + 1
            t["gd"] = t["gf"] - t["ga"]
        return table

    return {
        "form_home": form(m.home_team),
        "form_away": form(m.away_team),
        "h2h": h2h(m.home_team, m.away_team),
        "table": league_table(m.league),
        "stats": _match_stats_dict(m, db),
    }



@app.post("/api/admin/matches/{match_id}/stats")
def set_match_stats(match_id: int, data: dict, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    from models import MatchStats
    m = db.query(Match).get(match_id)
    if not m:
        raise HTTPException(404, "Матч не найден")
    s = db.query(MatchStats).filter(MatchStats.match_id == match_id).first()
    if not s:
        s = MatchStats(match_id=match_id)
        db.add(s)
    for f in ["shots_home", "shots_away", "shots_on_target_home", "shots_on_target_away", "possession_home", "possession_away", "corners_home", "corners_away", "yellow_home", "yellow_away", "red_home", "red_away"]:
        if f in data:
            setattr(s, f, int(data[f]))
    db.commit()
    return {"ok": True, "match_id": match_id}



@app.get("/api/matches/{match_id}/events")
def get_match_events(match_id: int, db: Session = Depends(get_db)):
    from models import MatchEvent
    m = db.query(Match).get(match_id)
    if not m:
        raise HTTPException(404, "Матч не найден")
    rows = db.query(MatchEvent).filter(
        MatchEvent.match_id == match_id
    ).order_by(MatchEvent.minute, MatchEvent.id).all()
    return [{
        "id": e.id, "minute": e.minute, "type": e.type,
        "team": e.team, "player": e.player, "detail": e.detail,
        "created_at": e.created_at.isoformat() if e.created_at else None,
    } for e in rows]


@app.post("/api/admin/matches/{match_id}/events")
async def add_match_event(match_id: int, data: dict,
                          admin: User = Depends(require_admin),
                          db: Session = Depends(get_db)):
    from models import MatchEvent
    m = db.query(Match).get(match_id)
    if not m:
        raise HTTPException(404, "Матч не найден")
    etype = (data.get("type") or "").strip().lower()
    if etype not in ("goal", "yellow", "red", "sub", "injury"):
        raise HTTPException(400, "Неизвестный тип события")
    team = (data.get("team") or "").strip().lower()
    if team not in ("home", "away", ""):
        raise HTTPException(400, "team должен быть home/away")
    minute = int(data.get("minute") or 0)
    player = (data.get("player") or "").strip()[:100]
    detail = (data.get("detail") or "").strip()[:200]
    event = MatchEvent(
        match_id=match_id, minute=minute, type=etype,
        team=team, player=player, detail=detail
    )
    db.add(event)
    if etype == "goal" and team in ("home", "away"):
        if team == "home":
            m.home_score = (m.home_score or 0) + 1
        else:
            m.away_score = (m.away_score or 0) + 1
    db.commit()
    db.refresh(event)
    try:
        from live_system import post_system_message
        mn = str(minute) + chr(39)
        if etype == "goal":
            who = player or ("хозяева" if team == "home" else "гости")
            text = "⚽ ГОЛ! " + who + " (" + mn + ") — " + (m.home_team or "") + " " + str(m.home_score) + ":" + str(m.away_score) + " " + (m.away_team or "")
        elif etype == "yellow":
            text = "🟨 Жёлтая: " + player + " (" + mn + ")"
        elif etype == "red":
            text = "🟥 Красная: " + player + " (" + mn + ")"
        elif etype == "sub":
            text = "🔄 Замена: " + player + " (" + mn + ")"
        elif etype == "injury":
            text = "🚑 Травма: " + player + " (" + mn + ")"
        else:
            text = "📌 " + player + " (" + mn + ")"
        await post_system_message(db, match_id, text)
    except Exception as exc:
        print("[EVENT CHAT ERR]", exc)
    return {"ok": True, "id": event.id}

@app.get("/api/matches/{match_id}/messages")
def match_messages(match_id: int, limit: int = Query(50, le=200),
                   user: Optional[User] = Depends(get_current_user_optional),
                   db: Session = Depends(get_db)):
    rows = (
        db.query(Message)
        .filter(Message.match_id == match_id, Message.is_hidden == False)
        .order_by(Message.id.desc())
        .limit(limit).all()
    )
    rows.reverse()
    out = []
    for r in rows:
        author = db.query(User).get(r.user_id)
        likes_count = db.query(MessageLike).filter(MessageLike.message_id == r.id).count()
        liked_by_me = False
        if user:
            liked_by_me = db.query(MessageLike).filter(
                MessageLike.message_id == r.id, MessageLike.user_id == user.id
            ).first() is not None
        out.append({
            "id": r.id, "user_id": r.user_id,
            "username": author.username if author else "?",
            "role": author.role if author else "newbie",
            "avatar_url": user_avatar(author) if author else "",
            "text": r.text,
            "likes_count": likes_count,
            "liked_by_me": liked_by_me,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        })
    return out


@app.post("/api/messages/{message_id}/like")
def toggle_like(message_id: int, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    if not user.is_verified:
        raise HTTPException(403, "Подтвердите email, чтобы ставить лайки")
    if is_user_banned(user, db):
        raise HTTPException(403, "Вы забанены")
    msg = db.query(Message).get(message_id)
    if not msg:
        raise HTTPException(404, "Сообщение не найдено")
    if msg.is_hidden:
        raise HTTPException(400, "Сообщение скрыто")
    existing = db.query(MessageLike).filter(
        MessageLike.user_id == user.id, MessageLike.message_id == message_id
    ).first()
    if existing:
        db.delete(existing); db.commit()
        return {"liked": False}
    db.add(MessageLike(user_id=user.id, message_id=message_id))
    db.commit()
    return {"liked": True}


# ---------- прогнозы ----------
@app.post("/api/matches/{match_id}/prediction")
def save_prediction(match_id: int, data: PredictionIn,
                    user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if not user.is_verified:
        raise HTTPException(403, "Подтвердите email, чтобы делать прогнозы")
    if is_user_banned(user, db):
        raise HTTPException(403, "Вы забанены")
    m = db.query(Match).get(match_id)
    if not m:
        raise HTTPException(404, "Матч не найден")
    if m.status == "finished":
        raise HTTPException(400, "Матч завершён, прогнозы не принимаются")
    if not (0 <= data.home_score <= 99) or not (0 <= data.away_score <= 99):
        raise HTTPException(400, "Счёт должен быть 0–99")
    p = db.query(Prediction).filter(
        Prediction.user_id == user.id, Prediction.match_id == match_id
    ).first()
    if p:
        p.home_score = data.home_score; p.away_score = data.away_score
    else:
        p = Prediction(user_id=user.id, match_id=match_id,
                       home_score=data.home_score, away_score=data.away_score)
        db.add(p)
    db.commit()
    new_ach = check_achievements(user, db)
    return {"ok": True, "home_score": p.home_score, "away_score": p.away_score,
            "new_achievements": new_ach}


@app.get("/api/matches/{match_id}/prediction/me")
def my_prediction(match_id: int, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    p = db.query(Prediction).filter(
        Prediction.user_id == user.id, Prediction.match_id == match_id
    ).first()
    if not p:
        return None
    return {"home_score": p.home_score, "away_score": p.away_score,
            "points": p.points, "scored": bool(p.scored)}


@app.get("/api/matches/{match_id}/predictions")
def match_predictions(match_id: int, db: Session = Depends(get_db)):
    settle_predictions(db)
    rows = db.query(Prediction).filter(Prediction.match_id == match_id).order_by(
        Prediction.points.desc(), Prediction.id
    ).all()
    out = []
    for p in rows:
        u = db.query(User).get(p.user_id)
        out.append({
            "id": p.id, "user_id": p.user_id,
            "username": u.username if u else "?",
            "avatar_url": user_avatar(u) if u else "",
            "home_score": p.home_score, "away_score": p.away_score,
            "points": p.points, "scored": bool(p.scored),
        })
    return out


@app.get("/api/matches/{match_id}/prediction-stats")
def prediction_stats(match_id: int, db: Session = Depends(get_db)):
    m = db.query(Match).get(match_id)
    if not m:
        raise HTTPException(404, "Матч не найден")
    rows = db.query(Prediction).filter(Prediction.match_id == match_id).all()
    total = len(rows)
    if total == 0:
        return {
            "total": 0, "home_win": 0, "draw": 0, "away_win": 0,
            "home_win_count": 0, "draw_count": 0, "away_win_count": 0,
            "popular_scores": [],
        }
    home_wins = draws = away_wins = 0
    scores = {}
    for p in rows:
        if p.home_score > p.away_score:
            home_wins += 1
        elif p.home_score < p.away_score:
            away_wins += 1
        else:
            draws += 1
        key = (p.home_score, p.away_score)
        scores[key] = scores.get(key, 0) + 1
    popular = sorted(scores.items(), key=lambda x: -x[1])[:5]
    return {
        "total": total,
        "home_win": round(100 * home_wins / total),
        "draw": round(100 * draws / total),
        "away_win": round(100 * away_wins / total),
        "home_win_count": home_wins,
        "draw_count": draws,
        "away_win_count": away_wins,
        "popular_scores": [
            {"home_score": k[0], "away_score": k[1], "count": v}
            for k, v in popular
        ],
    }




# ---------- прогнозы на статистику ----------
def settle_stat_predictions(db):
    from models import Match, MatchStats, StatPrediction
    rows = db.query(StatPrediction).filter(StatPrediction.scored == False).all()
    changed = False
    for p in rows:
        m = db.query(Match).get(p.match_id)
        if not m or m.status != "finished":
            continue
        correct = None
        if p.market == "btts":
            correct = (m.home_score > 0 and m.away_score > 0) == p.prediction
        elif p.market == "total_over_2_5":
            correct = (m.home_score + m.away_score > 2.5) == p.prediction
        elif p.market == "corners_over_9_5":
            s = db.query(MatchStats).filter(MatchStats.match_id == m.id).first()
            if s and ((s.corners_home or 0) + (s.corners_away or 0)) > 0:
                correct = ((s.corners_home or 0) + (s.corners_away or 0) > 9.5) == p.prediction
        elif p.market == "cards_over_3_5":
            s = db.query(MatchStats).filter(MatchStats.match_id == m.id).first()
            if s:
                tc = (s.yellow_home or 0) + (s.yellow_away or 0) + (s.red_home or 0) + (s.red_away or 0)
                if tc > 0:
                    correct = (tc > 3.5) == p.prediction
        if correct is not None:
            p.points = 3 if correct else 0
            p.scored = True
            changed = True
    if changed:
        db.commit()


@app.post("/api/matches/{match_id}/stat-prediction")
def save_stat_prediction(match_id: int, data: dict,
                          user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)):
    from models import StatPrediction
    if not user.is_verified:
        raise HTTPException(403, "Подтвердите email")
    if is_user_banned(user, db):
        raise HTTPException(403, "Вы забанены")
    m = db.query(Match).get(match_id)
    if not m:
        raise HTTPException(404, "Матч не найден")
    if m.status == "finished":
        raise HTTPException(400, "Матч завершён")
    market = (data.get("market") or "").strip().lower()
    if market not in ("btts", "total_over_2_5", "corners_over_9_5", "cards_over_3_5"):
        raise HTTPException(400, "market: btts | total_over_2_5 | corners_over_9_5 | cards_over_3_5")
    if "prediction" not in data or not isinstance(data["prediction"], bool):
        raise HTTPException(400, "prediction: true или false")
    pred = data["prediction"]
    p = db.query(StatPrediction).filter(
        StatPrediction.user_id == user.id,
        StatPrediction.match_id == match_id,
        StatPrediction.market == market
    ).first()
    if p:
        p.prediction = pred
    else:
        p = StatPrediction(user_id=user.id, match_id=match_id, market=market, prediction=pred)
        db.add(p)
    db.commit()
    return {"ok": True, "market": market, "prediction": pred}


@app.get("/api/matches/{match_id}/stat-predictions/me")
def my_stat_predictions(match_id: int, user: User = Depends(get_current_user),
                         db: Session = Depends(get_db)):
    from models import StatPrediction
    settle_stat_predictions(db)
    rows = db.query(StatPrediction).filter(
        StatPrediction.user_id == user.id,
        StatPrediction.match_id == match_id
    ).all()
    return {r.market: {"prediction": bool(r.prediction), "points": r.points, "scored": bool(r.scored)}
            for r in rows}


@app.get("/api/matches/{match_id}/stat-predictions/summary")
def stat_predictions_summary(match_id: int, db: Session = Depends(get_db)):
    from models import StatPrediction
    settle_stat_predictions(db)
    rows = db.query(StatPrediction).filter(StatPrediction.match_id == match_id).all()
    by_market = {}
    for r in rows:
        mm = by_market.setdefault(r.market, {"yes": 0, "no": 0, "total": 0})
        if r.prediction:
            mm["yes"] += 1
        else:
            mm["no"] += 1
        mm["total"] += 1
    return by_market

# ---------- голосование ----------
@app.post("/api/matches/{match_id}/vote")
def save_vote(match_id: int, data: dict,
              user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    if not user.is_verified:
        raise HTTPException(403, "Подтвердите email, чтобы голосовать")
    if is_user_banned(user, db):
        raise HTTPException(403, "Вы забанены")
    m = db.query(Match).get(match_id)
    if not m:
        raise HTTPException(404, "Матч не найден")
    if m.status != "finished":
        raise HTTPException(400, "Голосование доступно только после завершения матча")
    
    player_id = data.get("player_id")
    name = None
    
    if player_id:
        player = db.query(MatchPlayer).filter(
            MatchPlayer.id == player_id, MatchPlayer.match_id == match_id
        ).first()
        if player:
            name = player.player_name
    
    if not name:
        name = str(data.get("player_name", "")).strip()
        if not name:
            raise HTTPException(400, "Имя игрока обязательно")
        if len(name) > 80:
            raise HTTPException(400, "Слишком длинное имя")
        ok, err = check_text(name)
        if not ok:
            raise HTTPException(400, err)
    
    v = db.query(PlayerVote).filter(
        PlayerVote.user_id == user.id, PlayerVote.match_id == match_id
    ).first()
    if v:
        v.player_name = name
    else:
        v = PlayerVote(user_id=user.id, match_id=match_id, player_name=name)
        db.add(v)
    db.commit()
    new_ach = check_achievements(user, db)
    return {"ok": True, "player_name": name, "new_achievements": new_ach}


@app.get("/api/matches/{match_id}/vote/me")
def my_vote(match_id: int, user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    v = db.query(PlayerVote).filter(
        PlayerVote.user_id == user.id, PlayerVote.match_id == match_id
    ).first()
    if not v:
        return None
    return {"player_name": v.player_name}


@app.get("/api/matches/{match_id}/players")
def get_match_players(match_id: int, db: Session = Depends(get_db)):
    m = db.query(Match).get(match_id)
    if not m:
        raise HTTPException(404, "Матч не найден")
    players = db.query(MatchPlayer).filter(MatchPlayer.match_id == match_id).order_by(MatchPlayer.team, MatchPlayer.player_number).all()
    home = [{"id": p.id, "name": p.player_name, "number": p.player_number, "position": p.position} for p in players if p.team == "home"]
    away = [{"id": p.id, "name": p.player_name, "number": p.player_number, "position": p.position} for p in players if p.team == "away"]
    return {"match_id": match_id, "has_lineup": len(players) > 0, "home": home, "away": away}

@app.get("/api/matches/{match_id}/votes")
def match_votes(match_id: int, db: Session = Depends(get_db)):
    rows = db.query(PlayerVote).filter(PlayerVote.match_id == match_id).all()
    counts = {}
    for r in rows:
        counts[r.player_name] = counts.get(r.player_name, 0) + 1
    items = [{"player_name": k, "count": v} for k, v in counts.items()]
    items.sort(key=lambda x: -x["count"])
    return items




# ---------- дуэли прогнозистов ----------
def settle_duels(db):
    from models import Duel, Prediction
    rows = db.query(Duel).filter(Duel.status.in_(["pending", "accepted"])).all()
    changed = False
    for d in rows:
        m = db.query(Match).get(d.match_id)
        if not m or m.status != "finished":
            continue
        cp = db.query(Prediction).filter(Prediction.user_id == d.challenger_id, Prediction.match_id == d.match_id).first()
        op = db.query(Prediction).filter(Prediction.user_id == d.opponent_id, Prediction.match_id == d.match_id).first()
        cpts = (cp.points or 0) if (cp and cp.scored) else 0
        opts = (op.points or 0) if (op and op.scored) else 0
        d.challenger_points = cpts
        d.opponent_points = opts
        d.status = "finished"
        if cpts > opts:
            d.winner_id = d.challenger_id
        elif opts > cpts:
            d.winner_id = d.opponent_id
        else:
            d.winner_id = None
        changed = True
        if d.winner_id:
            w = db.query(User).get(d.winner_id)
            if w:
                w.reputation = (w.reputation or 0) + 5
            try:
                create_notification(db, d.winner_id, "duel_win", "🏆 Вы выиграли дуэль: " + m.home_team + " — " + m.away_team, "#duel/" + str(d.id))
                loser = d.opponent_id if d.winner_id == d.challenger_id else d.challenger_id
                create_notification(db, loser, "duel_lose", "😞 Вы проиграли дуэль: " + m.home_team + " — " + m.away_team, "#duel/" + str(d.id))
            except Exception:
                pass
        else:
            try:
                create_notification(db, d.challenger_id, "duel_draw", "🤝 Ничья в дуэли", "#duel/" + str(d.id))
                create_notification(db, d.opponent_id, "duel_draw", "🤝 Ничья в дуэли", "#duel/" + str(d.id))
            except Exception:
                pass
    if changed:
        db.commit()


@app.post("/api/duels")
def create_duel(data: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from models import Duel
    if is_user_banned(user, db):
        raise HTTPException(403, "Вы забанены")
    match_id = data.get("match_id")
    opp_name = (data.get("opponent_username") or "").strip()
    if not match_id or not opp_name:
        raise HTTPException(400, "Нужны match_id и opponent_username")
    m = db.query(Match).get(match_id)
    if not m:
        raise HTTPException(404, "Матч не найден")
    if m.status == "finished":
        raise HTTPException(400, "Матч уже завершён")
    opp = db.query(User).filter(User.username == opp_name).first()
    if not opp:
        raise HTTPException(404, "Соперник не найден")
    if opp.id == user.id:
        raise HTTPException(400, "Нельзя вызвать себя")
    from sqlalchemy import or_ as _or, and_ as _and
    existing = db.query(Duel).filter(
        Duel.match_id == match_id,
        Duel.status.in_(["pending", "accepted"]),
        _or(
            _and(Duel.challenger_id == user.id, Duel.opponent_id == opp.id),
            _and(Duel.challenger_id == opp.id, Duel.opponent_id == user.id),
        )
    ).first()
    if existing:
        raise HTTPException(400, "Дуэль на этот матч уже есть")
    d = Duel(match_id=match_id, challenger_id=user.id, opponent_id=opp.id, status="pending")
    db.add(d)
    db.commit()
    db.refresh(d)
    try:
        create_notification(db, opp.id, "duel_challenge", "⚔️ Вам бросили вызов: " + m.home_team + " — " + m.away_team, "#duel/" + str(d.id))
    except Exception:
        pass
    return {"ok": True, "id": d.id}


@app.post("/api/duels/{duel_id}/accept")
def accept_duel(duel_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from models import Duel
    d = db.query(Duel).get(duel_id)
    if not d:
        raise HTTPException(404, "Дуэль не найдена")
    if d.opponent_id != user.id:
        raise HTTPException(403, "Только соперник может принять")
    if d.status != "pending":
        raise HTTPException(400, "Дуэль не в статусе pending")
    m = db.query(Match).get(d.match_id)
    if m and m.status == "finished":
        raise HTTPException(400, "Матч уже завершён")
    d.status = "accepted"
    db.commit()
    return {"ok": True, "status": d.status}


@app.post("/api/duels/{duel_id}/decline")
def decline_duel(duel_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from models import Duel
    d = db.query(Duel).get(duel_id)
    if not d:
        raise HTTPException(404, "Дуэль не найдена")
    if d.opponent_id != user.id and d.challenger_id != user.id:
        raise HTTPException(403, "Это не ваша дуэль")
    if d.status != "pending":
        raise HTTPException(400, "Дуэль не в статусе pending")
    d.status = "declined"
    db.commit()
    return {"ok": True}


@app.get("/api/duels/my")
def my_duels(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from models import Duel
    settle_duels(db)
    rows = db.query(Duel).filter(
        (Duel.challenger_id == user.id) | (Duel.opponent_id == user.id)
    ).order_by(Duel.id.desc()).limit(100).all()
    out = []
    for d in rows:
        m = db.query(Match).get(d.match_id)
        ch = db.query(User).get(d.challenger_id)
        op = db.query(User).get(d.opponent_id)
        out.append({
            "id": d.id, "match_id": d.match_id,
            "home_team": m.home_team if m else "?",
            "away_team": m.away_team if m else "?",
            "status": d.status,
            "challenger": {"id": ch.id, "username": ch.username} if ch else None,
            "opponent": {"id": op.id, "username": op.username} if op else None,
            "challenger_points": d.challenger_points,
            "opponent_points": d.opponent_points,
            "winner_id": d.winner_id,
            "is_challenger": d.challenger_id == user.id,
            "created_at": d.created_at.isoformat() if d.created_at else None,
        })
    return out


@app.get("/api/duels/{duel_id}")
def duel_detail(duel_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from models import Duel
    settle_duels(db)
    d = db.query(Duel).get(duel_id)
    if not d:
        raise HTTPException(404, "Дуэль не найдена")
    if d.challenger_id != user.id and d.opponent_id != user.id:
        raise HTTPException(403, "Это не ваша дуэль")
    m = db.query(Match).get(d.match_id)
    ch = db.query(User).get(d.challenger_id)
    op = db.query(User).get(d.opponent_id)
    return {
        "id": d.id, "match_id": d.match_id, "status": d.status,
        "match": {"home_team": m.home_team, "away_team": m.away_team, "home_score": m.home_score, "away_score": m.away_score, "status": m.status} if m else None,
        "challenger": {"id": ch.id, "username": ch.username} if ch else None,
        "opponent": {"id": op.id, "username": op.username} if op else None,
        "challenger_points": d.challenger_points,
        "opponent_points": d.opponent_points,
        "winner_id": d.winner_id,
    }

# ---------- рейтинг ----------
def compute_leaderboard(db: Session, user_ids=None):
    settle_predictions(db)
    q = db.query(Prediction).filter(Prediction.scored == True)
    if user_ids is not None:
        if not user_ids:
            return []
        q = q.filter(Prediction.user_id.in_(user_ids))
    rows = q.all()
    stats = {}
    for p in rows:
        s = stats.setdefault(p.user_id, {"total": 0, "exact": 0, "outcome": 0})
        s["total"] += p.points or 0
        if p.points == 3:
            s["exact"] += 1
        elif p.points == 1:
            s["outcome"] += 1
    out = []
    for uid, s in stats.items():
        u = db.query(User).get(uid)
        if not u:
            continue
        out.append({
            "user_id": u.id, "username": u.username,
            "avatar_url": user_avatar(u),
            "total_points": s["total"],
            "exact_count": s["exact"], "outcome_count": s["outcome"],
        })
    out.sort(key=lambda x: -x["total_points"])
    return out


@app.get("/api/leaderboard/predictions")
def leaderboard(db: Session = Depends(get_db)):
    return compute_leaderboard(db)[:50]


# ---------- приватные лиги ----------
@app.post("/api/leagues")
def create_league(data: LeagueIn, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    if not user.is_verified:
        raise HTTPException(403, "Подтвердите email")
    if is_user_banned(user, db):
        raise HTTPException(403, "Вы забанены")
    name = (data.name or "").strip()
    if not name:
        raise HTTPException(400, "Название лиги обязательно")
    if len(name) > 100:
        raise HTTPException(400, "Слишком длинное название")
    ok, err = check_text(name)
    if not ok:
        raise HTTPException(400, err)
    code = gen_league_code()
    while db.query(PredictionLeague).filter(PredictionLeague.code == code).first():
        code = gen_league_code()
    league = PredictionLeague(name=name, code=code, created_by=user.id)
    db.add(league); db.commit(); db.refresh(league)
    db.add(LeagueMember(league_id=league.id, user_id=user.id))
    db.commit()
    return {"id": league.id, "name": league.name, "code": league.code}


@app.post("/api/leagues/join")
def join_league(data: JoinLeagueIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    if not user.is_verified:
        raise HTTPException(403, "Подтвердите email")
    if is_user_banned(user, db):
        raise HTTPException(403, "Вы забанены")
    code = (data.code or "").strip().upper()
    if not code:
        raise HTTPException(400, "Введите код")
    league = db.query(PredictionLeague).filter(PredictionLeague.code == code).first()
    if not league:
        raise HTTPException(404, "Лига с таким кодом не найдена")
    existing = db.query(LeagueMember).filter(
        LeagueMember.league_id == league.id, LeagueMember.user_id == user.id
    ).first()
    if existing:
        return {"id": league.id, "name": league.name, "code": league.code, "already": True}
    db.add(LeagueMember(league_id=league.id, user_id=user.id))
    db.commit()
    return {"id": league.id, "name": league.name, "code": league.code}


@app.get("/api/leagues/my")
def my_leagues(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    members = db.query(LeagueMember).filter(LeagueMember.user_id == user.id).all()
    out = []
    for m in members:
        league = db.query(PredictionLeague).get(m.league_id)
        if not league:
            continue
        members_count = db.query(LeagueMember).filter(LeagueMember.league_id == league.id).count()
        out.append({
            "id": league.id, "name": league.name, "code": league.code,
            "members_count": members_count,
            "created_by_me": league.created_by == user.id,
        })
    return out


@app.get("/api/leagues/{league_id}")
def league_detail(league_id: int, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    league = db.query(PredictionLeague).get(league_id)
    if not league:
        raise HTTPException(404, "Лига не найдена")
    is_member = db.query(LeagueMember).filter(
        LeagueMember.league_id == league_id, LeagueMember.user_id == user.id
    ).first() is not None
    members = db.query(LeagueMember).filter(LeagueMember.league_id == league_id).all()
    member_ids = [m.user_id for m in members]
    lb = compute_leaderboard(db, user_ids=member_ids)
    return {
        "id": league.id, "name": league.name, "code": league.code if is_member else None,
        "created_by": league.created_by,
        "is_member": is_member,
        "members_count": len(members),
        "leaderboard": lb,
    }


@app.post("/api/leagues/{league_id}/leave")
def leave_league(league_id: int, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    league = db.query(PredictionLeague).get(league_id)
    if not league:
        raise HTTPException(404, "Лига не найдена")
    if league.created_by == user.id:
        raise HTTPException(400, "Создатель не может покинуть лигу (можно только удалить)")
    m = db.query(LeagueMember).filter(
        LeagueMember.league_id == league_id, LeagueMember.user_id == user.id
    ).first()
    if not m:
        raise HTTPException(400, "Вы не состоите в лиге")
    db.delete(m); db.commit()
    return {"ok": True}


@app.delete("/api/leagues/{league_id}")
def delete_league(league_id: int, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    league = db.query(PredictionLeague).get(league_id)
    if not league:
        raise HTTPException(404, "Лига не найдена")
    if league.created_by != user.id and user.role != "admin":
        raise HTTPException(403, "Удалять лигу может только её создатель")
    db.query(LeagueMember).filter(LeagueMember.league_id == league_id).delete()
    db.delete(league); db.commit()
    return {"ok": True}




# ---------- мини-опросы в чате ----------
import json as _json

@app.post("/api/matches/{match_id}/polls")
async def create_poll(match_id: int, data: dict,
                      admin: User = Depends(require_admin),
                      db: Session = Depends(get_db)):
    from models import Poll
    m = db.query(Match).get(match_id)
    if not m:
        raise HTTPException(404, "Матч не найден")
    q = (data.get("question") or "").strip()
    opts = data.get("options") or []
    if not q or len(q) > 200:
        raise HTTPException(400, "Нужен question (до 200 символов)")
    if not isinstance(opts, list) or len(opts) < 2 or len(opts) > 4:
        raise HTTPException(400, "options: список из 2-4 вариантов")
    opts = [str(x).strip() for x in opts if str(x).strip()]
    if len(opts) < 2:
        raise HTTPException(400, "Минимум 2 непустых варианта")
    p = Poll(match_id=match_id, question=q, options=_json.dumps(opts, ensure_ascii=False),
             created_by=admin.id)
    db.add(p); db.commit(); db.refresh(p)
    try:
        from live_system import post_system_message
        lines = ["📊 ОПРОС: " + q]
        for i, o in enumerate(opts):
            lines.append(str(i + 1) + ") " + o)
        lines.append("Голосуй: /api/polls/" + str(p.id) + "/vote")
        await post_system_message(db, match_id, " ".join(lines))
    except Exception as exc:
        print("[POLL CHAT ERR]", exc)
    return {"ok": True, "id": p.id, "options_count": len(opts)}


@app.post("/api/polls/{poll_id}/vote")
def poll_vote(poll_id: int, data: dict,
              user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    from models import Poll, PollVote
    if is_user_banned(user, db):
        raise HTTPException(403, "Вы забанены")
    p = db.query(Poll).get(poll_id)
    if not p:
        raise HTTPException(404, "Опрос не найден")
    if p.status != "open":
        raise HTTPException(400, "Опрос закрыт")
    try:
        opts = _json.loads(p.options)
    except Exception:
        opts = []
    idx = data.get("option_index")
    if not isinstance(idx, int) or idx < 0 or idx >= len(opts):
        raise HTTPException(400, "option_index: 0.." + str(len(opts) - 1))
    existing = db.query(PollVote).filter(
        PollVote.poll_id == poll_id, PollVote.user_id == user.id
    ).first()
    if existing:
        raise HTTPException(400, "Вы уже голосовали")
    db.add(PollVote(poll_id=poll_id, user_id=user.id, option_index=idx))
    db.commit()
    return {"ok": True, "option_index": idx}


@app.get("/api/matches/{match_id}/polls")
def list_polls(match_id: int,
               user: Optional[User] = Depends(get_current_user_optional),
               db: Session = Depends(get_db)):
    from models import Poll, PollVote
    rows = db.query(Poll).filter(Poll.match_id == match_id).order_by(Poll.id.desc()).limit(30).all()
    out = []
    for p in rows:
        try:
            opts = _json.loads(p.options)
        except Exception:
            opts = []
        counts = [0] * len(opts)
        all_votes = db.query(PollVote).filter(PollVote.poll_id == p.id).all()
        for v in all_votes:
            if 0 <= v.option_index < len(counts):
                counts[v.option_index] += 1
        my_vote = None
        if user:
            mv = db.query(PollVote).filter(
                PollVote.poll_id == p.id, PollVote.user_id == user.id
            ).first()
            if mv:
                my_vote = mv.option_index
        out.append({
            "id": p.id, "match_id": p.match_id,
            "question": p.question,
            "options": [{"index": i, "text": o, "votes": counts[i]} for i, o in enumerate(opts)],
            "total_votes": sum(counts),
            "status": p.status,
            "correct_option": p.correct_option,
            "my_vote": my_vote,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        })
    return out


@app.post("/api/polls/{poll_id}/close")
async def close_poll(poll_id: int, data: dict,
                     admin: User = Depends(require_admin),
                     db: Session = Depends(get_db)):
    from models import Poll, PollVote
    p = db.query(Poll).get(poll_id)
    if not p:
        raise HTTPException(404, "Опрос не найден")
    if p.status == "closed":
        raise HTTPException(400, "Уже закрыт")
    try:
        opts = _json.loads(p.options)
    except Exception:
        opts = []
    correct = data.get("correct_option")
    if correct is not None:
        if not isinstance(correct, int) or correct < 0 or correct >= len(opts):
            raise HTTPException(400, "correct_option вне диапазона")
        p.correct_option = correct
    p.status = "closed"
    db.commit()
    try:
        from live_system import post_system_message
        votes = db.query(PollVote).filter(PollVote.poll_id == p.id).all()
        counts = [0] * len(opts)
        for v in votes:
            if 0 <= v.option_index < len(counts):
                counts[v.option_index] += 1
        parts = []
        for i, o in enumerate(opts):
            parts.append(str(i + 1) + ") " + o + " — " + str(counts[i]))
        txt = "🏁 ОПРОС ЗАКРЫТ: " + p.question + " | " + " · ".join(parts)
        if p.correct_option is not None and 0 <= p.correct_option < len(opts):
            txt += " | ✅ Победитель: " + opts[p.correct_option]
        await post_system_message(db, p.match_id, txt)
    except Exception as exc:
        print("[POLL CLOSE CHAT ERR]", exc)
    return {"ok": True, "status": "closed", "correct_option": p.correct_option}

# ---------- WebSocket чат ----------
class Room:
    def __init__(self):
        self.connections = []


rooms: dict = {}
_last_msg_time: dict = {}


@app.websocket("/ws/chat/{match_id}")
async def chat_ws(ws: WebSocket, match_id: int, token: str = Query(...)):
    try:
        payload = jwt.decode(token, os.getenv("SECRET_KEY"),
                             algorithms=["HS256"])
        user_id = int(payload["sub"])
    except Exception:
        await ws.close(code=4401)
        return

    db = SessionLocal()
    try:
        u = db.query(User).get(user_id)
        if not u:
            await ws.close(code=4401); return
        m = db.query(Match).get(match_id)
        if not m:
            await ws.close(code=4404); return

        await ws.accept()
        room = rooms.setdefault(match_id, Room())
        room.connections.append(ws)

        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
                text = (data.get("text") or "").strip()
            except Exception:
                text = raw.strip()
            if not text:
                continue
            if not u.is_verified:
                await ws.send_json({"error": "Подтвердите email в профиле, чтобы писать в чат"})
                continue
            if is_user_banned(u, db):
                await ws.send_json({"error": "Вы забанены и не можете писать в чат"})
                continue
            if u.can_chat_after and datetime.utcnow() < u.can_chat_after:
                await ws.send_json({"error": "Новичкам нельзя писать 72 часа после регистрации"})
                continue
            now_ts = time.monotonic()
            prev_ts = _last_msg_time.get(user_id, 0)
            if now_ts - prev_ts < 1.0:
                await ws.send_json({"error": "Слишком часто. Подождите секунду."})
                continue
            _last_msg_time[user_id] = now_ts
            ok, err = check_text(text)
            if not ok:
                await ws.send_json({"error": err}); continue

            msg = Message(match_id=match_id, user_id=user_id, text=text)
            db.add(msg); db.commit(); db.refresh(msg)
            payload = {
                "id": msg.id, "user_id": user_id, "username": u.username,
                "role": u.role, "avatar_url": user_avatar(u),
                "text": text, "likes_count": 0, "liked_by_me": False,
                "created_at": msg.created_at.isoformat() if msg.created_at else None,
            }
            for c in list(room.connections):
                try:
                    await c.send_json(payload)
                except Exception:
                    if c in room.connections:
                        room.connections.remove(c)
            new_ach = check_achievements(u, db)
            for a in new_ach:
                try: await ws.send_json({"type": "achievement", "achievement": a})
                except Exception: pass
    except WebSocketDisconnect:
        room = rooms.get(match_id)
        if room and ws in room.connections:
            room.connections.remove(ws)
    finally:
        db.close()


# ---------- жалобы ----------
@app.post("/api/messages/{message_id}/report")
def report_message(message_id: int, data: ReportIn,
                   user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    msg = db.query(Message).get(message_id)
    if not msg:
        raise HTTPException(404, "Сообщение не найдено")
    db.add(Report(message_id=message_id, user_id=user.id, reason=data.reason))
    msg.report_count = (msg.report_count or 0) + 1
    if msg.report_count >= 3:
        msg.is_hidden = True
    db.commit()
    return {"ok": True}


# ---------- модерация ----------
@app.get("/api/admin/reports")
def admin_reports(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    msgs = db.query(Message).filter(Message.report_count > 0).order_by(
        Message.report_count.desc()
    ).all()
    out = []
    for m in msgs:
        author = db.query(User).get(m.user_id)
        out.append({
            "id": m.id, "match_id": m.match_id, "text": m.text,
            "username": author.username if author else "?",
            "user_id": m.user_id,
            "report_count": m.report_count,
            "is_hidden": m.is_hidden,
        })
    return out


@app.post("/api/admin/messages/{message_id}/hide")
def admin_hide_message(message_id: int, admin: User = Depends(require_admin),
                       db: Session = Depends(get_db)):
    msg = db.query(Message).get(message_id)
    if not msg:
        raise HTTPException(404, "Сообщение не найдено")
    msg.is_hidden = True
    db.commit()
    author = db.query(User).get(msg.user_id)
    if author: recalculate_reputation(author, db)
    return {"ok": True, "is_hidden": True}


@app.post("/api/admin/messages/{message_id}/show")
def admin_show_message(message_id: int, admin: User = Depends(require_admin),
                       db: Session = Depends(get_db)):
    msg = db.query(Message).get(message_id)
    if not msg:
        raise HTTPException(404, "Сообщение не найдено")
    msg.is_hidden = False
    msg.report_count = 0
    db.commit()
    author = db.query(User).get(msg.user_id)
    if author: recalculate_reputation(author, db)
    return {"ok": True, "is_hidden": False}


@app.get("/api/admin/users")
def admin_users(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    users = db.query(User).order_by(User.reputation.desc()).all()
    out = []
    for u in users:
        active_ban = db.query(Ban).filter(
            Ban.user_id == u.id,
            or_(Ban.until.is_(None), Ban.until > datetime.utcnow())
        ).first()
        out.append({
            "id": u.id, "username": u.username, "role": u.role,
            "reputation": u.reputation,
            "is_banned": bool(active_ban),
            "ban_until": active_ban.until.isoformat() if active_ban and active_ban.until else None,
            "is_permanent_ban": bool(active_ban and active_ban.until is None),
        })
    return out


@app.post("/api/admin/users/{user_id}/ban")
def admin_ban_user(user_id: int, data: BanIn,
                   admin: User = Depends(require_admin),
                   db: Session = Depends(get_db)):
    u = db.query(User).get(user_id)
    if not u:
        raise HTTPException(404, "Пользователь не найден")
    if u.role == "admin":
        raise HTTPException(400, "Нельзя забанить админа")
    until = None
    if data.days is not None:
        until = datetime.utcnow() + timedelta(days=data.days)
    db.add(Ban(user_id=user_id, admin_id=admin.id, reason=data.reason or "", until=until))
    db.commit()
    recalculate_reputation(u, db)
    return {"ok": True}


@app.post("/api/admin/users/{user_id}/unban")
def admin_unban_user(user_id: int, admin: User = Depends(require_admin),
                     db: Session = Depends(get_db)):
    bans = db.query(Ban).filter(Ban.user_id == user_id).all()
    for b in bans:
        db.delete(b)
    db.commit()
    u = db.query(User).get(user_id)
    if u: recalculate_reputation(u, db)
    return {"ok": True}


# ---------- сообщества ----------
@app.get("/api/communities")
def list_communities(db: Session = Depends(get_db)):
    return [{"id": c.id, "name": c.name, "description": c.description}
            for c in db.query(Community).all()]


@app.post("/api/communities")
def create_community(data: dict, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    if is_user_banned(user, db):
        raise HTTPException(403, "Вы забанены")
    name = (data.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "Название обязательно")
    if db.query(Community).filter(Community.name == name).first():
        raise HTTPException(400, "Сообщество уже существует")
    c = Community(name=name, description=data.get("description") or "", created_by=user.id)
    db.add(c); db.commit(); db.refresh(c)
    new_ach = check_achievements(user, db)
    return {"id": c.id, "name": c.name, "description": c.description,
            "new_achievements": new_ach}


@app.get("/api/communities/{cid}/posts")
def list_posts(cid: int, db: Session = Depends(get_db)):
    rows = db.query(Post).filter(Post.community_id == cid).order_by(Post.id.desc()).all()
    out = []
    for p in rows:
        u = db.query(User).get(p.user_id)
        out.append({
            "id": p.id, "title": p.title, "body": p.body,
            "user_id": p.user_id,
            "username": u.username if u else "?",
            "avatar_url": user_avatar(u) if u else "",
            "created_at": p.created_at.isoformat() if p.created_at else None,
        })
    return out


@app.post("/api/communities/{cid}/posts")
def create_post(cid: int, data: PostIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    if is_user_banned(user, db):
        raise HTTPException(403, "Вы забанены")
    if not db.query(Community).get(cid):
        raise HTTPException(404, "Сообщество не найдено")
    ok, err = check_text(data.title + " " + data.body)
    if not ok:
        raise HTTPException(400, err)
    p = Post(community_id=cid, user_id=user.id, title=data.title, body=data.body)
    db.add(p); db.commit(); db.refresh(p)
    return {"id": p.id, "title": p.title, "body": p.body}


# ---------- профиль ----------
@app.get("/api/users/{user_id}")
def profile(user_id: int, db: Session = Depends(get_db)):
    u = db.query(User).get(user_id)
    if not u:
        raise HTTPException(404, "Пользователь не найден")
    check_achievements(u, db)
    details = recalculate_reputation(u, db)

    msgs = db.query(Message).filter(Message.user_id == u.id, Message.is_hidden == False).count()
    posts = db.query(Post).filter(Post.user_id == u.id).count()
    pred_rows = db.query(Prediction).filter(
        Prediction.user_id == u.id, Prediction.scored == True
    ).all()
    pred_points = sum(p.points or 0 for p in pred_rows)
    exact = sum(1 for p in pred_rows if p.points == 3)
    outcome = sum(1 for p in pred_rows if p.points == 1)
    pred_count = len(pred_rows)
    max_possible = pred_count * 3
    accuracy = round(100 * pred_points / max_possible) if max_possible > 0 else 0

    best_prediction = None
    exact_rows = [p for p in pred_rows if p.points == 3]
    if exact_rows:
        bp = exact_rows[0]
        bm = db.query(Match).get(bp.match_id)
        if bm:
            best_prediction = {
                "home_team": bm.home_team,
                "away_team": bm.away_team,
                "home_score": bp.home_score,
                "away_score": bp.away_score,
            }

    unlocked_ids = {ua.achievement_id for ua in db.query(UserAchievement).filter(
        UserAchievement.user_id == u.id).all()}
    all_ach = db.query(Achievement).order_by(Achievement.id).all()
    ach_list = [{
        "code": a.code, "name": a.name, "description": a.description,
        "icon": a.icon, "unlocked": a.id in unlocked_ids,
    } for a in all_ach]
    unlocked_count = sum(1 for a in ach_list if a["unlocked"])

    return {
        "id": u.id, "username": u.username,
        "avatar_url": user_avatar(u),
        "favorite_club": u.favorite_club,
        "reputation": u.reputation, "role": u.role,
        "bio": u.bio or "", "is_verified": bool(u.is_verified),
        "messages_count": msgs, "posts_count": posts,
        "pred_points": pred_points, "pred_exact": exact, "pred_count": pred_count,
        "pred_outcome_count": outcome, "pred_accuracy": accuracy,
        "best_prediction": best_prediction,
        "achievements": ach_list,
        "achievements_unlocked": unlocked_count,
        "achievements_total": len(ach_list),
        "reputation_details": details,
    }




# ---------- косметика (трата кармы) ----------
COSMETIC_CATALOG = {
    "frame_gold":   {"slot": "avatar_frame",     "value": "gold",     "name": "Золотая рамка",   "price": 50},
    "frame_fire":   {"slot": "avatar_frame",     "value": "fire",     "name": "Огненная рамка",  "price": 80},
    "nick_red":     {"slot": "nickname_color",   "value": "#e53935",  "name": "Красный ник",    "price": 30},
    "nick_gold":    {"slot": "nickname_color",   "value": "#f9a825",  "name": "Золотой ник",    "price": 60},
    "react_goat":   {"slot": "special_reaction", "value": "🐐",       "name": "Реакция 🐐",      "price": 40},
    "react_crown":  {"slot": "special_reaction", "value": "👑",       "name": "Реакция 👑",      "price": 70},
}

def _user_cosmetics(user, db):
    from models import UserCosmetic
    return {c.code for c in db.query(UserCosmetic).filter(UserCosmetic.user_id == user.id).all()}

@app.get("/api/cosmetics/catalog")
def cosmetics_catalog(user: Optional[User] = Depends(get_current_user_optional),
                      db: Session = Depends(get_db)):
    owned = _user_cosmetics(user, db) if user else set()
    out = []
    for code, meta in COSMETIC_CATALOG.items():
        out.append({
            "code": code, "slot": meta["slot"], "value": meta["value"],
            "name": meta["name"], "price": meta["price"],
            "owned": code in owned,
            "equipped": bool(user and getattr(user, meta["slot"], "") == meta["value"]),
        })
    return {"catalog": out, "reputation": user.reputation if user else 0}


@app.post("/api/cosmetics/{code}/buy")
def buy_cosmetic(code: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from models import UserCosmetic
    if is_user_banned(user, db):
        raise HTTPException(403, "Вы забанены")
    if code not in COSMETIC_CATALOG:
        raise HTTPException(404, "Такой косметики нет")
    meta = COSMETIC_CATALOG[code]
    if db.query(UserCosmetic).filter(
        UserCosmetic.user_id == user.id, UserCosmetic.code == code
    ).first():
        raise HTTPException(400, "Уже куплено")
    if (user.reputation or 0) < meta["price"]:
        raise HTTPException(400, "Не хватает репутации (нужно " + str(meta["price"]) + ")")
    user.reputation -= meta["price"]
    db.add(UserCosmetic(user_id=user.id, code=code))
    setattr(user, meta["slot"], meta["value"])
    db.commit()
    return {"ok": True, "code": code, "reputation": user.reputation,
            "equipped_slot": meta["slot"], "equipped_value": meta["value"]}


@app.post("/api/cosmetics/{code}/equip")
def equip_cosmetic(code: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from models import UserCosmetic
    if code not in COSMETIC_CATALOG:
        raise HTTPException(404, "Такой косметики нет")
    if not db.query(UserCosmetic).filter(
        UserCosmetic.user_id == user.id, UserCosmetic.code == code
    ).first():
        raise HTTPException(403, "Сначала купи")
    meta = COSMETIC_CATALOG[code]
    setattr(user, meta["slot"], meta["value"])
    db.commit()
    return {"ok": True, "equipped_slot": meta["slot"], "equipped_value": meta["value"]}


@app.post("/api/cosmetics/unequip/{slot}")
def unequip_cosmetic(slot: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if slot not in ("avatar_frame", "nickname_color", "special_reaction"):
        raise HTTPException(400, "Неверный слот")
    setattr(user, slot, "")
    db.commit()
    return {"ok": True}

# ---------- PWA ----------
@app.get("/sw.js")
def service_worker():
    return FileResponse("static/sw.js", media_type="application/javascript",
                        headers={"Service-Worker-Allowed": "/"})


@app.get("/manifest.json")
def manifest():
    return FileResponse("static/manifest.json", media_type="application/manifest+json")


# ---------- статика ----------
app.mount("/", StaticFiles(directory="static", html=True), name="static")
from chat_extra import router as chat_extra_router
app.include_router(chat_extra_router)

from live_extra import router as live_extra_router
app.include_router(live_extra_router)


# --- Авто-сообщения при синхронизации матчей ---
_orig_sync_matches = sync_matches

async def _wrapped_sync_matches():
    from database import SessionLocal
    from models import Match
    db = SessionLocal()
    before = {}
    try:
        for m in db.query(Match).all():
            before[m.id] = (
                getattr(m, "home_score", None),
                getattr(m, "away_score", None),
                getattr(m, "status", None),
            )
    finally:
        db.close()

    res = await _orig_sync_matches()

    try:
        from live_system import notify_score_change
        db = SessionLocal()
        try:
            for m in db.query(Match).all():
                if m.id in before:
                    oh, oa, ost = before[m.id]
                    await notify_score_change(db, m, oh, oa, ost)
        finally:
            db.close()
    except Exception as e:
        logger.info("[SYSMSG] warn:", e)
    return res

# заменяем старую функцию в startup-хуках FastAPI
try:
    hooks = app.router.on_startup
    for i, fn in enumerate(hooks):
        if getattr(fn, "__name__", "") == "sync_matches":
            hooks[i] = _wrapped_sync_matches
except Exception:
    pass

from security_extra import install_security
install_security(app)

from routers.health import router as health_router
app.include_router(health_router)

from community_extra import router as community_extra_router
app.include_router(community_extra_router)

from bg_sync import start_bg_sync
@app.on_event("startup")
async def _start_bg_sync():
    await start_bg_sync()

from achievements_extra import router as achievements_extra_router
app.include_router(achievements_extra_router)
