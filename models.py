from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, ForeignKey, UniqueConstraint
from sqlalchemy.sql import func
from database import Base


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(200), unique=True, nullable=True, index=True)
    password_hash = Column(String(255), nullable=False)
    favorite_club = Column(String(100), default="")
    reputation = Column(Integer, default=10)
    role = Column(String(20), default="newbie")
    created_at = Column(DateTime, server_default=func.now())
    can_chat_after = Column(DateTime, nullable=True)
    spoiler_free = Column(Boolean, default=False)
    bio = Column(Text, default="")
    is_verified = Column(Boolean, default=False)
    verification_code = Column(String(10), nullable=True)
    code_expires_at = Column(DateTime, nullable=True)
    avatar_url = Column(String(500), default="")


    avatar_frame = Column(String(50), default="")
    nickname_color = Column(String(50), default="")
    special_reaction = Column(String(50), default="")

class Match(Base):
    is_live = Column(Boolean, default=False)
    __tablename__ = "matches"
    id = Column(Integer, primary_key=True)
    external_id = Column(String(200), unique=True, nullable=True, index=True)
    league = Column(String(100), default="")
    home_team = Column(String(100))
    away_team = Column(String(100))
    home_logo = Column(String(500), default="")
    away_logo = Column(String(500), default="")
    home_score = Column(Integer, default=0)
    away_score = Column(Integer, default=0)
    status = Column(String(20), default="scheduled")
    minute = Column(Integer, default=0)
    kickoff = Column(DateTime)
    story = Column(Text, default="")


class Message(Base):
    is_system = Column(Boolean, default=False)
    reply_to_id = Column(Integer, ForeignKey('messages.id'), nullable=True)
    __tablename__ = "messages"
    id = Column(Integer, primary_key=True)
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    text = Column(Text, nullable=False)
    is_hidden = Column(Boolean, default=False)
    report_count = Column(Integer, default=0)
    created_at = Column(DateTime, server_default=func.now())


class MessageLike(Base):
    __tablename__ = "message_likes"
    __table_args__ = (
        UniqueConstraint("user_id", "message_id", name="uq_like_user_message"),
    )
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    message_id = Column(Integer, ForeignKey("messages.id"), nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class Ban(Base):
    __tablename__ = "bans"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    admin_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reason = Column(String(200), default="")
    until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class Community(Base):
    __tablename__ = "communities"
    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    description = Column(Text, default="")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)


class Post(Base):
    __tablename__ = "posts"
    id = Column(Integer, primary_key=True)
    community_id = Column(Integer, ForeignKey("communities.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(200), nullable=False)
    body = Column(Text, default="")
    created_at = Column(DateTime, server_default=func.now())


class Report(Base):
    __tablename__ = "reports"
    id = Column(Integer, primary_key=True)
    message_id = Column(Integer, ForeignKey("messages.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reason = Column(String(200), default="")
    created_at = Column(DateTime, server_default=func.now())


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        UniqueConstraint("user_id", "match_id", name="uq_prediction_user_match"),
    )
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=False)
    home_score = Column(Integer, nullable=False)
    away_score = Column(Integer, nullable=False)
    points = Column(Integer, default=0)
    scored = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())


class PlayerVote(Base):
    __tablename__ = "player_votes"
    __table_args__ = (
        UniqueConstraint("user_id", "match_id", name="uq_vote_user_match"),
    )
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=False)
    player_name = Column(String(80), nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class Achievement(Base):
    __tablename__ = "achievements"
    id = Column(Integer, primary_key=True)
    code = Column(String(50), unique=True, nullable=False)
    name = Column(String(100), nullable=False)
    description = Column(String(200), default="")
    icon = Column(String(10), default="🏅")


class UserAchievement(Base):
    __tablename__ = "user_achievements"
    __table_args__ = (
        UniqueConstraint("user_id", "achievement_id", name="uq_user_achievement"),
    )
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    achievement_id = Column(Integer, ForeignKey("achievements.id"), nullable=False)
    unlocked_at = Column(DateTime, server_default=func.now())


class PredictionLeague(Base):
    __tablename__ = "prediction_leagues"
    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    code = Column(String(20), unique=True, nullable=False, index=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class LeagueMember(Base):
    __tablename__ = "league_members"
    __table_args__ = (
        UniqueConstraint("league_id", "user_id", name="uq_league_member"),
    )
    id = Column(Integer, primary_key=True)
    league_id = Column(Integer, ForeignKey("prediction_leagues.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    joined_at = Column(DateTime, server_default=func.now())


class Follow(Base):
    __tablename__ = "follows"
    __table_args__ = (
        UniqueConstraint("follower_id", "following_id", name="uq_follow"),
    )
    id = Column(Integer, primary_key=True)
    follower_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    following_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime, server_default=func.now())


class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    type = Column(String(50), nullable=False)
    text = Column(Text, default="")
    link = Column(String(300), default="")
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())

class MessageReaction(Base):
    __tablename__ = "message_reactions"
    __table_args__ = (UniqueConstraint("message_id", "user_id", "emoji", name="uq_msg_user_emoji"),)
    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(Integer, ForeignKey("messages.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    emoji = Column(String, nullable=False)


class PostLike(Base):
    __tablename__ = "post_likes"
    __table_args__ = (UniqueConstraint("post_id", "user_id", name="uq_post_user_like"),)
    id = Column(Integer, primary_key=True, index=True)
    post_id = Column(Integer, ForeignKey("posts.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

class PostComment(Base):
    __tablename__ = "post_comments"
    id = Column(Integer, primary_key=True, index=True)
    post_id = Column(Integer, ForeignKey("posts.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    text = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class UserStreak(Base):
    __tablename__ = "user_streaks"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    current_streak = Column(Integer, default=0)
    longest_streak = Column(Integer, default=0)
    reputation = Column(Integer, default=0)
    last_active_date = Column(String, default="")

class MatchStats(Base):
    __tablename__ = "match_stats"
    id = Column(Integer, primary_key=True, index=True)
    match_id = Column(Integer, ForeignKey("matches.id"), unique=True, nullable=False, index=True)
    shots_home = Column(Integer, default=0)
    shots_away = Column(Integer, default=0)
    shots_on_target_home = Column(Integer, default=0)
    shots_on_target_away = Column(Integer, default=0)
    possession_home = Column(Integer, default=0)
    possession_away = Column(Integer, default=0)
    corners_home = Column(Integer, default=0)
    corners_away = Column(Integer, default=0)
    yellow_home = Column(Integer, default=0)
    yellow_away = Column(Integer, default=0)
    red_home = Column(Integer, default=0)
    red_away = Column(Integer, default=0)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class MatchEvent(Base):
    __tablename__ = "match_events"
    id = Column(Integer, primary_key=True, index=True)
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=False, index=True)
    minute = Column(Integer, default=0)
    type = Column(String(20), nullable=False)
    team = Column(String(10), default="")
    player = Column(String(100), default="")
    detail = Column(String(200), default="")
    created_at = Column(DateTime, default=datetime.utcnow)

class StatPrediction(Base):
    __tablename__ = "stat_predictions"
    __table_args__ = (UniqueConstraint("user_id", "match_id", "market", name="uq_stat_pred"),)
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=False, index=True)
    market = Column(String(40), nullable=False)
    prediction = Column(Boolean, nullable=False)
    points = Column(Integer, default=0)
    scored = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())

class Duel(Base):
    __tablename__ = "duels"
    id = Column(Integer, primary_key=True, index=True)
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=False, index=True)
    challenger_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    opponent_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    status = Column(String(20), default="pending")
    winner_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    challenger_points = Column(Integer, default=0)
    opponent_points = Column(Integer, default=0)
    created_at = Column(DateTime, server_default=func.now())

class Poll(Base):
    __tablename__ = "polls"
    id = Column(Integer, primary_key=True, index=True)
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=False, index=True)
    question = Column(String(200), nullable=False)
    options = Column(Text, nullable=False)
    status = Column(String(20), default="open")
    correct_option = Column(Integer, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class PollVote(Base):
    __tablename__ = "poll_votes"
    __table_args__ = (UniqueConstraint("poll_id", "user_id", name="uq_poll_vote"),)
    id = Column(Integer, primary_key=True, index=True)
    poll_id = Column(Integer, ForeignKey("polls.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    option_index = Column(Integer, nullable=False)
    created_at = Column(DateTime, server_default=func.now())

class UserCosmetic(Base):
    __tablename__ = "user_cosmetics"
    __table_args__ = (UniqueConstraint("user_id", "code", name="uq_user_cosmetic"),)
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    code = Column(String(50), nullable=False)
    purchased_at = Column(DateTime, server_default=func.now())



class LeagueStandings(Base):
    __tablename__ = "league_standings"
    id = Column(Integer, primary_key=True)
    league = Column(String, index=True)
    season = Column(Integer, index=True)
    data = Column(String)
    updated_at = Column(DateTime)


class PremiumUser(Base):
    __tablename__ = "premium_users"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, index=True)
    plan = Column(String, default="monthly")  # monthly / yearly / lifetime
    starts_at = Column(DateTime)
    expires_at = Column(DateTime, index=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime)
