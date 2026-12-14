import re
from collections.abc import Mapping
from datetime import UTC, date, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.board_vision_rules import (
    STAGES,
    Answer,
    Key,
    Progress,
    Side,
    Skill,
    StageLocked,
    State,
    apply_answers,
    next_check_at,
    valid_item,
)
from app.db import retry_deadlocks
from app.deps import UserId, UserSession, user_must_exist
from app.envelope import ApiError, Envelope, ok
from app.models import BoardVisionProgress

router = APIRouter(prefix="/board-vision")

MAX_ANSWERS = 40
MAX_MS = 600_000
MAX_ITEM_CHARS = 7
MAX_DAYS_OFF = 1
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
LOCKED = "That step is not open yet."
LOCK = text("select pg_advisory_xact_lock(hashtextextended(:name, 0))")
COLUMNS = (
    BoardVisionProgress.skill,
    BoardVisionProgress.side,
    BoardVisionProgress.item,
    BoardVisionProgress.state,
    BoardVisionProgress.run,
    BoardVisionProgress.run_days,
    BoardVisionProgress.last_day,
    BoardVisionProgress.due_on,
    BoardVisionProgress.updated_at,
)
ItemName = Annotated[str, Field(min_length=1, max_length=MAX_ITEM_CHARS)]


class AnswerBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill: Skill
    side: Side
    item: ItemName
    right: bool = Field(strict=True)
    ms: int = Field(strict=True, ge=0, le=MAX_MS)

    @model_validator(mode="after")
    def item_fits_skill(self) -> "AnswerBody":
        if not valid_item(self.skill, self.side, self.item):
            raise ValueError("item")
        return self


class Answers(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answers: list[AnswerBody] = Field(min_length=1, max_length=MAX_ANSWERS)
    played_on: date

    @field_validator("played_on", mode="before")
    @classmethod
    def only_an_iso_date(cls, value: Any) -> Any:
        if not isinstance(value, str) or not ISO_DATE.fullmatch(value):
            raise ValueError("played_on")
        return value


class Item(BaseModel):
    skill: Skill
    side: Side
    item: str
    state: State
    run: int
    run_days: int
    last_day: date | None
    due_on: date


class BoardVision(BaseModel):
    items: list[Item]
    next_check_at: datetime | None


def _order(key: Key) -> tuple[int, str]:
    return STAGES.index((key.skill, key.side)), key.item


def _view(rows: Mapping[Key, Progress], latest_update: datetime | None) -> BoardVision:
    return BoardVision(
        items=[
            Item(
                skill=key.skill,
                side=key.side,
                item=key.item,
                state=row.state,
                run=row.run,
                run_days=row.run_days,
                last_day=row.last_day,
                due_on=row.due_on,
            )
            for key, row in sorted(rows.items(), key=lambda pair: _order(pair[0]))
        ],
        next_check_at=next_check_at(rows, latest_update),
    )


def _rows_of(found: Any) -> tuple[dict[Key, Progress], datetime | None]:
    rows = {
        Key(row.skill, row.side, row.item): Progress(
            row.state, row.run, row.run_days, row.last_day, row.due_on
        )
        for row in found
    }
    return rows, max((row.updated_at for row in found), default=None)


def _read(
    session: Session, user_id: UUID
) -> tuple[dict[Key, Progress], datetime | None]:
    return _rows_of(
        session.execute(
            select(*COLUMNS).where(BoardVisionProgress.user_id == user_id)
        ).all()
    )


def _upsert(user_id: UUID, touched: Mapping[Key, Progress]) -> Any:
    new = insert(BoardVisionProgress).values(
        [
            {
                "user_id": user_id,
                "skill": key.skill,
                "side": key.side,
                "item": key.item,
                "state": row.state,
                "run": row.run,
                "run_days": row.run_days,
                "last_day": row.last_day,
                "due_on": row.due_on,
            }
            for key, row in touched.items()
        ]
    )
    return new.on_conflict_do_update(
        index_elements=[
            BoardVisionProgress.user_id,
            BoardVisionProgress.skill,
            BoardVisionProgress.side,
            BoardVisionProgress.item,
        ],
        set_={
            "state": new.excluded.state,
            "run": new.excluded.run,
            "run_days": new.excluded.run_days,
            "last_day": new.excluded.last_day,
            "due_on": new.excluded.due_on,
            "updated_at": func.now(),
        },
        where=BoardVisionProgress.user_id == user_id,
    ).returning(*COLUMNS)


def save_answers(
    session: Session, user_id: UUID, answers: list[Answer], played_on: date
) -> BoardVision:
    session.execute(LOCK, {"name": f"board_vision:{user_id}"})
    stored, latest = _read(session, user_id)
    touched = apply_answers(stored, answers, played_on)
    saved, saved_at = _rows_of(session.execute(_upsert(user_id, touched)).all())
    updates = [at for at in (latest, saved_at) if at is not None]
    return _view({**stored, **saved}, max(updates, default=None))


def _check_window(played_on: date) -> None:
    today = datetime.now(UTC).date()
    if abs((played_on - today).days) > MAX_DAYS_OFF:
        raise ApiError(422)


@router.get("/progress")
def get_progress(user_id: UserId, session: UserSession) -> Envelope[BoardVision]:
    return ok(_view(*_read(session, user_id)))


@router.post("/answers")
def post_answers(
    body: Answers, request: Request, user_id: UserId
) -> Envelope[BoardVision]:
    _check_window(body.played_on)
    answers = [Answer(**answer.model_dump()) for answer in body.answers]
    try:
        with user_must_exist():
            saved = retry_deadlocks(
                request.app.state.database,
                user_id,
                lambda session: save_answers(session, user_id, answers, body.played_on),
            )
    except StageLocked:
        raise ApiError(422, "stage_locked", LOCKED) from None
    return ok(saved)
