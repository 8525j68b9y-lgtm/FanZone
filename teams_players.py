from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import desc, asc
from auth import get_db
from models import Match

router = APIRouter(prefix="/api/team", tags=["teams"])

@router.get("/{team_name:path}")
def get_team_info(team_name: str, db: Session = Depends(get_db)):
    team_name_clean = team_name.strip()
    
    recent_matches = db.query(Match).filter(
        (Match.home_team == team_name_clean) | (Match.away_team == team_name_clean),
        Match.status == "finished"
    ).order_by(desc(Match.kickoff)).limit(5).all()
    
    upcoming_matches = db.query(Match).filter(
        (Match.home_team == team_name_clean) | (Match.away_team == team_name_clean),
        Match.status.in_(["scheduled", "live"])
    ).order_by(asc(Match.kickoff)).limit(5).all()
    
    all_matches = db.query(Match).filter(
        (Match.home_team == team_name_clean) | (Match.away_team == team_name_clean)
    ).all()
    
    stats = {"played": len(all_matches), "wins": 0, "draws": 0, "losses": 0, "goals_for": 0, "goals_against": 0}
    
    for m in all_matches:
        is_home = (m.home_team == team_name_clean)
        goals_for = (m.home_score or 0) if is_home else (m.away_score or 0)
        goals_against = (m.away_score or 0) if is_home else (m.home_score or 0)
        stats["goals_for"] += goals_for
        stats["goals_against"] += goals_against
        if m.status == "finished":
            if goals_for > goals_against: stats["wins"] += 1
            elif goals_for == goals_against: stats["draws"] += 1
            else: stats["losses"] += 1

    form = []
    for m in recent_matches:
        is_home = (m.home_team == team_name_clean)
        goals_for = (m.home_score or 0) if is_home else (m.away_score or 0)
        goals_against = (m.away_score or 0) if is_home else (m.home_score or 0)
        if goals_for > goals_against: form.append("W")
        elif goals_for == goals_against: form.append("D")
        else: form.append("L")
            
    logo = ""
    for m in all_matches:
        if m.home_team == team_name_clean and m.home_logo:
            logo = m.home_logo
            break
        elif m.away_team == team_name_clean and m.away_logo:
            logo = m.away_logo
            break

    return {
        "name": team_name_clean,
        "logo": logo,
        "stats": stats,
        "form": form,
        "recent_matches": [{"id": m.id, "date": m.kickoff.isoformat() if m.kickoff else None, "home_team": m.home_team, "away_team": m.away_team, "home_score": m.home_score, "away_score": m.away_score, "status": m.status} for m in recent_matches],
        "upcoming_matches": [{"id": m.id, "date": m.kickoff.isoformat() if m.kickoff else None, "home_team": m.home_team, "away_team": m.away_team, "status": m.status} for m in upcoming_matches]
    }
