from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.deps import UserId, UserSession, user_must_exist
from app.envelope import ApiError, Envelope, ok
from app.models import RatingGoal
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


@router.get("")
def list_goals(user_id: UserId, session: UserSession) -> Envelope[list[Goal]]:
    rows = session.execute(
        select(*COLUMNS)
        .where(RatingGoal.user_id == user_id)
        .order_by(RatingGoal.site, RatingGoal.time_class)
    ).all()
    return ok([Goal.model_validate(row) for row in rows])


@router.put("/{site}/{time_class}")
def set_goal(
    site: Site,
    time_class: TimeClass,
    body: SetGoal,
    user_id: UserId,
    session: UserSession,
) -> Envelope[Goal]:
    new = insert(RatingGoal).values(
        user_id=user_id,
        site=site,
        time_class=time_class,
        current_rating=body.current_rating,
        goal_rating=body.goal_rating,
    )
    upsert = new.on_conflict_do_update(
        index_elements=[RatingGoal.user_id, RatingGoal.site, RatingGoal.time_class],
        set_={
            "current_rating": new.excluded.current_rating,
            "goal_rating": new.excluded.goal_rating,
        },
    ).returning(*COLUMNS)
    with user_must_exist():
        row = session.execute(upsert).one()
    return ok(Goal.model_validate(row))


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
