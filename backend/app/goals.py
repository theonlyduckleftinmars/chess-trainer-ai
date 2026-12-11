from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ScalarSelect, delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.deps import UserId, UserSession, user_must_exist
from app.envelope import ApiError, Envelope, ok
from app.models import AccountRating, RatingGoal
from app.vocab import Site, TimeClass

router = APIRouter(prefix="/goals")

Rating = Annotated[int, Field(ge=100, le=3500)]

COLUMNS = (
    RatingGoal.site,
    RatingGoal.time_class,
    RatingGoal.current_rating,
    RatingGoal.goal_rating,
)


class SetGoal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    current_rating: Rating
    goal_rating: Rating


class Goal(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    site: Site
    time_class: TimeClass
    current_rating: int
    goal_rating: int


class SyncedGoal(Goal):
    rating_synced_at: datetime | None


def _synced(column: Any, user_id: Any, site: Any, time_class: Any) -> ScalarSelect[Any]:
    return (
        select(column)
        .where(
            AccountRating.user_id == user_id,
            AccountRating.site == site,
            AccountRating.time_class == time_class,
        )
        .scalar_subquery()
    )


@router.get("")
def list_goals(user_id: UserId, session: UserSession) -> Envelope[list[SyncedGoal]]:
    synced_at = _synced(
        AccountRating.updated_at,
        RatingGoal.user_id,
        RatingGoal.site,
        RatingGoal.time_class,
    )
    rows = session.execute(
        select(*COLUMNS, synced_at.label("rating_synced_at"))
        .where(RatingGoal.user_id == user_id)
        .order_by(RatingGoal.site, RatingGoal.time_class)
    ).all()
    return ok([SyncedGoal.model_validate(row) for row in rows])


@router.put("/{site}/{time_class}")
def set_goal(
    site: Site,
    time_class: TimeClass,
    body: SetGoal,
    user_id: UserId,
    session: UserSession,
) -> Envelope[SyncedGoal]:
    synced = _synced(AccountRating.rating, user_id, site, time_class)
    new = insert(RatingGoal).values(
        user_id=user_id,
        site=site,
        time_class=time_class,
        current_rating=func.coalesce(synced, body.current_rating),
        goal_rating=body.goal_rating,
    )
    upsert = new.on_conflict_do_update(
        index_elements=[RatingGoal.user_id, RatingGoal.site, RatingGoal.time_class],
        set_={
            "current_rating": new.excluded.current_rating,
            "goal_rating": new.excluded.goal_rating,
        },
    ).returning(
        *COLUMNS,
        _synced(AccountRating.updated_at, user_id, site, time_class).label(
            "rating_synced_at"
        ),
    )
    with user_must_exist():
        row = session.execute(upsert).one()
    return ok(SyncedGoal.model_validate(row))


@router.delete("/{site}/{time_class}")
def remove_goal(
    site: Site, time_class: TimeClass, user_id: UserId, session: UserSession
) -> Envelope[None]:
    removed = session.execute(
        delete(RatingGoal)
        .where(
            RatingGoal.user_id == user_id,
            RatingGoal.site == site,
            RatingGoal.time_class == time_class,
        )
        .returning(RatingGoal.id)
    ).first()
    if removed is None:
        raise ApiError(404)
    return ok(None)
