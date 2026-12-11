import logging
import os
import re
import sys
import traceback

from sqlalchemy.exc import DBAPIError

ACCESS = logging.getLogger("app.access")
PROBLEMS = logging.getLogger("app.problems")

SILENCED = {
    "uvicorn.access": None,
    "sqlalchemy": logging.WARNING,
    "chess": logging.CRITICAL,
}
FRAMES_SHOWN = 3
FOREIGN_KEY_VIOLATION = "23503"
UNIQUE_VIOLATION = "23505"
APP_DIR = os.path.dirname(os.path.abspath(__file__)) + os.sep
SQLSTATE = re.compile(r"[A-Z0-9]{5}")
_MARK = "_chess_coach_handler"


def configure_logging() -> None:
    app_logger = logging.getLogger("app")
    if not any(getattr(h, _MARK, False) for h in app_logger.handlers):
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
        )
        setattr(handler, _MARK, True)
        app_logger.addHandler(handler)
    app_logger.setLevel(logging.INFO)
    for name, level in SILENCED.items():
        logger = logging.getLogger(name)
        if level is None:
            logger.disabled = True
        else:
            logger.setLevel(level)


def sqlstate(error: BaseException) -> str | None:
    if not isinstance(error, DBAPIError) or error.orig is None or not error.orig.args:
        return None
    fields = error.orig.args[0]
    code = fields.get("C") if isinstance(fields, dict) else None
    return code if isinstance(code, str) and SQLSTATE.fullmatch(code) else None


def _locations(frames: list[traceback.FrameSummary]) -> list[traceback.FrameSummary]:
    ours = [f for f in frames if f.filename.startswith(APP_DIR)]
    if not ours:
        return frames[-FRAMES_SHOWN:]
    raised = frames[-1:] if frames[-1] is not ours[-1] else []
    return [*ours[-FRAMES_SHOWN:], *raised]


def describe_error(error: BaseException) -> str:
    # A message can hold request data, so only the type, a checked SQLSTATE and
    # code locations are kept
    frames = _locations(traceback.extract_tb(error.__traceback__))
    where = " > ".join(
        f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno}:{f.name}" for f in frames
    )
    state = sqlstate(error)
    kind = type(error).__qualname__ + (f" sqlstate={state}" if state else "")
    return f"{kind} at {where or 'unknown'}"
