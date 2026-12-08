from datetime import timedelta

from sqlalchemy import and_, func

from app.models import Game

ACTIVE = ("queued", "running")
ANALYSIS_DEAD_AFTER = timedelta(minutes=20)
TIMED_OUT = "analysis_timed_out"
DEAD = and_(
    Game.analysis_status.in_(ACTIVE),
    Game.analysis_started_at < func.now() - ANALYSIS_DEAD_AFTER,
)
