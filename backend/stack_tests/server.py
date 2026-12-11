from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request
from sqlalchemy import func, insert, select, text
from starlette.responses import StreamingResponse

from app.deps import UserId, UserSession
from app.envelope import Envelope, ok
from app.explanations import ProviderGate
from app.main import app_from_env
from app.models import ChessAccount, Game, RatingGoal
from stack_tests.data import valid_values
from stack_tests.stack_explainer import StackExplainer, decode

LEAKY_EMAIL = "someone@example.com"


def app_for_tests() -> FastAPI:
    app = app_from_env()

    @app.get("/test/open")
    def open_read() -> Envelope[str]:
        return ok("open")

    @app.get("/test/read")
    def read(user_id: UserId) -> Envelope[str]:
        return ok(str(user_id))

    @app.post("/test/write")
    def write(user_id: UserId) -> Envelope[str]:
        return ok(str(user_id))

    @app.get("/test/games")
    def games(session: UserSession) -> Envelope[list[dict[str, str]]]:
        rows = session.execute(select(Game.id, Game.user_id)).all()
        return ok([{"id": str(r.id), "user_id": str(r.user_id)} for r in rows])

    @app.get("/test/games/{game_id}")
    def game(game_id: UUID, session: UserSession) -> Envelope[dict[str, str]]:
        found = session.execute(
            select(Game.id, Game.user_id).where(Game.id == game_id)
        ).one_or_none()
        if found is None:
            raise HTTPException(404)
        return ok({"id": str(found.id), "user_id": str(found.user_id)})

    @app.get("/test/identity")
    def identity(session: UserSession) -> Envelope[dict[str, Any]]:
        row = session.execute(
            text(
                "select current_user, auth.uid()::text, "
                "current_setting('statement_timeout')"
            )
        ).one()
        return ok({"role": row[0], "uid": row[1], "statement_timeout": row[2]})

    @app.post("/test/accounts")
    def create_account(session: UserSession, user_id: UserId) -> Envelope[str]:
        session.execute(
            insert(ChessAccount).values(
                user_id=user_id, site="lichess", username="kept"
            )
        )
        return ok("created")

    @app.post("/test/accounts/rollback")
    def create_then_fail(session: UserSession, user_id: UserId) -> Envelope[str]:
        session.execute(
            insert(ChessAccount).values(
                user_id=user_id, site="lichess", username="gone"
            )
        )
        session.flush()
        raise HTTPException(404)

    @app.get("/test/accounts")
    def accounts(session: UserSession) -> Envelope[list[str]]:
        return ok(list(session.scalars(select(ChessAccount.username))))

    @app.post("/test/commit-order")
    def commit_order(
        request: Request, session: UserSession, user_id: UserId
    ) -> StreamingResponse:
        marker = uuid4().hex
        session.add(Game(**valid_values("games", user_id, external_id=marker)))

        def body() -> Iterator[bytes]:
            with request.app.state.database.transaction(user_id) as other:
                seen = other.scalar(
                    select(func.count())
                    .select_from(Game)
                    .where(Game.external_id == marker)
                )
            yield b"visible" if seen else b"invisible"

        return StreamingResponse(body())

    @app.post("/test/db-error/unique")
    def db_unique(value: str, session: UserSession, user_id: UserId) -> Envelope[str]:
        for _ in range(2):
            session.add(
                RatingGoal(
                    user_id=user_id,
                    site="lichess",
                    time_class="blitz",
                    current_rating=1000,
                    goal_rating=1500,
                )
            )
        return ok("unreachable")

    @app.get("/test/db-error/input")
    def db_input(value: str, session: UserSession) -> Envelope[int]:
        found = session.execute(text("select cast(:v as integer)"), {"v": value})
        return ok(found.scalar_one())

    @app.get("/test/db-error/timeout")
    def db_timeout(session: UserSession) -> Envelope[None]:
        session.execute(text("set local statement_timeout = 100"))
        session.execute(text("select pg_sleep(2)"))
        return ok(None)

    @app.post("/test/explainer")
    def attach_explainer(request: Request, body: dict[str, Any]) -> Envelope[None]:
        answers = [decode(answer) for answer in body["answers"]]
        request.app.state.explainer = StackExplainer(answers, body["hold"])
        request.app.state.llm_gate = ProviderGate()
        return ok(None)

    @app.delete("/test/explainer")
    def detach_explainer(request: Request) -> Envelope[None]:
        held = request.app.state.explainer
        request.app.state.explainer = None
        request.app.state.llm_gate = ProviderGate()
        if held is not None:
            held.released.set()
        return ok(None)

    @app.get("/test/explainer")
    def explainer_state(request: Request) -> Envelope[dict[str, int]]:
        held = request.app.state.explainer
        return ok({"calls": len(held.calls), "waiting": held.waiting})

    @app.post("/test/explainer/release")
    def release_explainer(request: Request) -> Envelope[None]:
        request.app.state.explainer.released.set()
        return ok(None)

    @app.get("/test/boom")
    def boom() -> Envelope[None]:
        raise RuntimeError(f"failed for {LEAKY_EMAIL}")

    @app.get("/test/stream-boom")
    def stream_boom() -> StreamingResponse:
        def chunks() -> Any:
            yield b"first"
            raise RuntimeError(f"failed for {LEAKY_EMAIL}")

        return StreamingResponse(chunks())

    return app
