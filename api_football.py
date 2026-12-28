import os
import json
import httpx
from datetime import datetime, timedelta
from models import LeagueStandings

API_KEY = os.getenv("API_FOOTBALL_KEY", "")
BASE = "https://api.api-sports.io/football"

# Маппинг названия лиги (как в SportScore) -> league_id в API-Football.
# Новые лиги добавляй сюда: id смотри на https://dashboard.api-football.com/football/leagues
LEAGUE_IDS = {
    "english premier league": 39,
    "premier league": 39,
    "championship": 40,
    "la liga": 140,
    "spanish la liga": 140,
    "segunda division": 141,
    "serie a": 135,
    "italian serie a": 135,
    "serie b": 136,
    "bundesliga": 78,
    "german bundesliga": 78,
    "2. bundesliga": 79,
    "ligue 1": 61,
    "french ligue 1": 61,
    "ligue 2": 62,
    "uefa champions league": 2,
    "champions league": 2,
    "uefa europa league": 3,
    "europa league": 3,
    "eredivisie": 88,
    "dutch eredivisie": 88,
    "primeira liga": 94,
    "portuguese primeira liga": 94,
    "turkish super lig": 203,
    "super lig": 203,
    "belgian pro league": 135,
    "scottish premiership": 178,
    "russian premier league": 235,
    "premier liga": 235,
    "brasileirao": 71,
    "liga mx": 262,
    "major league soccer": 253,
    "mls": 253,
    "saudi pro league": 307,
    "j1 league": 98,
    "k league": 287,
    "greek super league": 179,
    "danish superliga": 103,
    "swedish allsvenskan": 126,
    "norwegian eliteserien": 124,
    "polish ekstraklasa": 162,
    "czech first league": 197,
    "ukrainian premier league": 255,
    "swiss super league": 209,
    "austrian bundesliga": 160,
}


def _norm(name):
    return " ".join((name or "").lower().strip().split())


def _season():
    now = datetime.utcnow()
    return now.year if now.month >= 7 else now.year - 1


def get_standings(league_name, db):
    # Возвращает таблицу лиги в формате, совместимом с локальной league_table,
    # или None (тогда используем локальную).
    if not API_KEY:
        return None
    lid = LEAGUE_IDS.get(_norm(league_name))
    if not lid:
        return None
    season = _season()
    cached = db.query(LeagueStandings).filter(
        LeagueStandings.league == _norm(league_name),
        LeagueStandings.season == season,
    ).first()
    fresh = cached and cached.updated_at and (
        datetime.utcnow() - cached.updated_at
    ) < timedelta(hours=6)
    if fresh:
        try:
            return json.loads(cached.data)
        except Exception:
            pass
    try:
        r = httpx.get(
            f"{BASE}/standings",
            params={"league": lid, "season": season},
            headers={"x-apisports-key": API_KEY},
            timeout=10,
        )
        r.raise_for_status()
        j = r.json()
        if j.get("errors"):
            return json.loads(cached.data) if cached else None
        resp = j.get("response") or []
        if not resp:
            return json.loads(cached.data) if cached else None
        groups = resp[0].get("league", {}).get("standings") or []
        if not groups:
            return json.loads(cached.data) if cached else None
        rows = []
        for t in groups[0]:
            all_ = t.get("all", {}) or {}
            goals = all_.get("goals", {}) or {}
            rows.append({
                "position": t.get("rank", 0),
                "team": t.get("team", {}).get("name", "?"),
                "played": all_.get("played", 0),
                "w": all_.get("win", 0),
                "d": all_.get("draw", 0),
                "l": all_.get("loss", 0),
                "gf": goals.get("for", 0),
                "ga": goals.get("against", 0),
                "pts": t.get("points", 0),
                "gd": t.get("goalsDiff", 0),
            })
        rows.sort(key=lambda x: (-x["pts"], -x["gd"], -x["gf"]))
        for i, x in enumerate(rows):
            x["position"] = i + 1
        if cached:
            cached.data = json.dumps(rows, ensure_ascii=False)
            cached.updated_at = datetime.utcnow()
        else:
            db.add(LeagueStandings(
                league=_norm(league_name), season=season,
                data=json.dumps(rows, ensure_ascii=False),
                updated_at=datetime.utcnow(),
            ))
        db.commit()
        return rows
    except Exception:
        return json.loads(cached.data) if cached else None
