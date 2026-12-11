from datetime import timedelta

from sqlalchemy import and_, func

from app.models import BotGame

ACTIVE = ("queued", "running")
BOT_GAME_DEAD_AFTER = timedelta(minutes=15)
TIMED_OUT = "bot_game_timed_out"
DEAD = and_(
    BotGame.status.in_(ACTIVE), BotGame.updated_at < func.now() - BOT_GAME_DEAD_AFTER
)
