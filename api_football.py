import os
import json
import httpx
from datetime import datetime, timedelta
from models import LeagueStandings

# Читаем .env напрямую (без python-dotenv)
def _load_env():
    try:
        for line in open(".env", encoding="utf-8"):
            if line.strip().startswith("FOOTBALL_DATA_KEY="):
                return line.split("=", 1)[1].strip()
    except FileNotFoundError:
        pass
    return ""

API_KEY = _load_env()
BASE = "https://api.football-data.org/v4"

# Маппинг названия лиги -> код в football-data.org
LEAGUE_CODES = {
    "english premier league": "PL",
    "premier league": "PL",
    "championship": "ELC",
    "la liga": "PD",
    "spanish la liga": "PD",
    "segunda division": "SD",
    "serie a": "SA",
    "italian serie a": "SA",
    "serie b": "SB",
    "bundesliga": "BL1",
    "german bundesliga": "BL1",
    "2. bundesliga": "BL2",
    "ligue 1": "FL1",
    "french ligue 1": "FL1",
    "ligue 2": "FL2",
    "uefa champions league": "CL",
    "champions league": "CL",
    "uefa europa league": "EL",
    "europa league": "EL",
    "eredivisie": "ERE",
    "dutch eredivisie": "ERE",
    "primeira liga": "PPL",
    "portuguese primeira liga": "PPL",
    "turkish super lig": "BSA",
    "super lig": "BSA",
    # "belgian pro league": "BSA",  # не в бесплатном плане
    "scottish premiership": "SPL",
    "russian premier league": "RPL",
    "premier liga": "RPL",
    "brasileirao": "BSA",
    "liga mx": "MEX",
    "major league soccer": "MLS",
    "mls": "MLS",
    "saudi pro league": "BSA",
    "j1 league": "JPL",
    "k league": "KOR",
    "greek super league": "GRC",
    "danish superliga": "DNK",
    "swedish allsvenskan": "SWE",
    "norwegian eliteserien": "NOR",
    "polish ekstraklasa": "POL",
    "czech first league": "CZE",
    "ukrainian premier league": "UKR",
    "swiss super league": "CHE",
    "austrian bundesliga": "AUT",
}


def _norm(name):
    return " ".join((name or "").lower().strip().split())


def get_standings(league_name, db):
    """Возвращает таблицу лиги в формате, совместимом с локальной league_table,
    или None (тогда используем локальную)."""
    if not API_KEY:
        print(f"[api_football] API_KEY не задан")
        return None
    code = LEAGUE_CODES.get(_norm(league_name))
    if not code:
        print(f"[api_football] Лига '{league_name}' не в маппинге")
        return None
    cached = db.query(LeagueStandings).filter(
        LeagueStandings.league == _norm(league_name),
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
            f"{BASE}/competitions/{code}/standings",
            headers={"X-Auth-Token": API_KEY},
            timeout=10,
        )
        r.raise_for_status()
        j = r.json()
        standings = j.get("standings") or []
        if not standings:
            print(f"[api_football] standings пустой для {code}")
            return json.loads(cached.data) if cached else None
        # Берём первую таблицу (обычно TOTAL)
        table = standings[0].get("table") or []
        rows = []
        for t in table:
            rows.append({
                "position": t.get("position", 0),
                "team": t.get("team", {}).get("name", "?"),
                "played": t.get("playedGames", 0),
                "w": t.get("won", 0),
                "d": t.get("draw", 0),
                "l": t.get("lost", 0),
                "gf": t.get("goalsFor", 0),
                "ga": t.get("goalsAgainst", 0),
                "pts": t.get("points", 0),
                "gd": t.get("goalDifference", 0),
            })
        rows.sort(key=lambda x: (-x["pts"], -x["gd"], -x["gf"]))
        for i, x in enumerate(rows):
            x["position"] = i + 1
        if cached:
            cached.data = json.dumps(rows, ensure_ascii=False)
            cached.updated_at = datetime.utcnow()
        else:
            db.add(LeagueStandings(
                league=_norm(league_name),
                data=json.dumps(rows, ensure_ascii=False),
                updated_at=datetime.utcnow(),
            ))
        db.commit()
        print(f"[api_football] Таблица {code} загружена: {len(rows)} команд")
        return rows
    except Exception as e:
        print(f"[api_football] Ошибка запроса: {e}")
        return json.loads(cached.data) if cached else None
