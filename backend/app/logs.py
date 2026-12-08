import logging
import sys
import traceback

ACCESS = logging.getLogger("app.access")
PROBLEMS = logging.getLogger("app.problems")

SILENCED = {
    "uvicorn.access": None,
    "sqlalchemy": logging.WARNING,
    "chess": logging.CRITICAL,
}
FRAMES_SHOWN = 3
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


def describe_error(error: BaseException) -> str:
    # A message can hold request data, so only the type and code locations are kept
    frames = traceback.extract_tb(error.__traceback__)[-FRAMES_SHOWN:]
    where = " > ".join(
        f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno}:{f.name}" for f in frames
    )
    return f"{type(error).__qualname__} at {where or 'unknown'}"
