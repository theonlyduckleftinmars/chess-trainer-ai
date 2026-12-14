import logging
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError

from app.game_check import ImportedGame
from app.sync_store import (
    AccountGone,
    AccountNotVerified,
    NewGame,
    SyncGone,
    SyncStore,
)
from tests.support import FakeDatabase

USER = uuid4()
SYNC = uuid4()
DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]


def game(n: int) -> ImportedGame:
    return ImportedGame(
        external_id=f"live-{n}",
        played_at=datetime(2026, 1, n + 1, tzinfo=UTC),
        time_class="rapid",
        user_color="black",
        result="draw",
        user_rating=1500,
        opponent_rating=1400,
        moves="e2e4 e7e5",
    )


def sql(statement: Any) -> str:
    return " ".join(str(statement.compile(dialect=DIALECT)).split())


def params(statement: Any) -> dict[str, Any]:
    return dict(statement.compile(dialect=DIALECT).params)


@pytest.fixture
def session() -> MagicMock:
    return MagicMock()


@pytest.fixture
def store(session: MagicMock) -> SyncStore:
    store = SyncStore(FakeDatabase(session))  # type: ignore[arg-type]
    return store


def test_every_step_runs_as_the_user(session: MagicMock) -> None:
    database = FakeDatabase(session)
    store = SyncStore(database)  # type: ignore[arg-type]
    session.scalar.return_value = "lichess"

    store.claim(USER, SYNC)
    store.username(USER, "lichess")
    store.last_synced_at(USER, "lichess")
    store.fail(USER, SYNC, "x", "lichess")

    assert database.opened_for == [USER, USER, USER, USER]


def test_claiming_moves_only_a_live_queued_sync_of_this_user_to_running(
    store: SyncStore, session: MagicMock
) -> None:
    session.scalar.return_value = "chesscom"

    assert store.claim(USER, SYNC) == "chesscom"

    [call] = session.scalar.call_args_list
    statement = call.args[0]
    text = sql(statement)
    assert text.startswith("UPDATE sync_jobs SET status=%(status)s")
    assert "sync_jobs.status = %(status_1)s" in text
    assert "NOT (sync_jobs.status IN" in text
    assert "sync_jobs.updated_at < now() - " in text
    assert "RETURNING sync_jobs.site" in text
    bound = list(params(statement).values())
    assert all(v in bound for v in (SYNC, USER, "queued", "running"))


def test_a_sync_that_is_not_queued_cannot_be_claimed(
    store: SyncStore, session: MagicMock
) -> None:
    session.scalar.return_value = None

    assert store.claim(USER, SYNC) is None


def linked_row(session: MagicMock, verified_at: datetime | None) -> None:
    row = SimpleNamespace(username="alice", verified_at=verified_at)
    session.execute.return_value.one_or_none.return_value = row


def test_the_username_is_the_one_linked_for_that_user_and_site(
    store: SyncStore, session: MagicMock
) -> None:
    linked_row(session, datetime(2026, 12, 9, tzinfo=UTC))

    assert store.username(USER, "lichess") == "alice"

    statement = session.execute.call_args.args[0]
    assert {USER, "lichess"} <= set(params(statement).values())
    assert "chess_accounts.username" in sql(statement)


def test_an_unlinked_site_has_no_username(store: SyncStore, session: MagicMock) -> None:
    session.execute.return_value.one_or_none.return_value = None

    assert store.username(USER, "lichess") is None


def test_an_unverified_lichess_account_is_refused(
    store: SyncStore, session: MagicMock
) -> None:
    linked_row(session, None)

    with pytest.raises(AccountNotVerified):
        store.username(USER, "lichess")


def test_an_unverified_chesscom_account_still_gives_its_username(
    store: SyncStore, session: MagicMock
) -> None:
    linked_row(session, None)

    assert store.username(USER, "chesscom") == "alice"


def test_the_last_sync_is_the_one_stored_on_that_users_account_for_that_site(
    store: SyncStore, session: MagicMock
) -> None:
    last = datetime(2026, 12, 9, tzinfo=UTC)
    session.scalar.return_value = last

    assert store.last_synced_at(USER, "chesscom") == last

    statement = session.scalar.call_args.args[0]
    assert {USER, "chesscom"} <= set(params(statement).values())
    assert "chess_accounts.last_synced_at" in sql(statement)


def stored(session: MagicMock, added: list[NewGame], dropped: list[UUID]) -> None:
    session.execute.return_value.all.return_value = added
    session.scalars.return_value.all.return_value = dropped


def new(n: int = 0) -> NewGame:
    return NewGame(uuid4(), datetime(2026, 1, n + 1, tzinfo=UTC))


def test_saving_inserts_the_games_ignoring_duplicates_then_trims_to_500(
    store: SyncStore, session: MagicMock
) -> None:
    stored(session, [new(0), new(1), new(2)], [])
    session.scalar.return_value = SYNC

    store.save(USER, SYNC, "chesscom", [game(0), game(1), game(2)], 4)

    insert = session.execute.call_args.args[0]
    delete = session.scalars.call_args.args[0]
    insert_sql = sql(insert)
    assert insert_sql.startswith("INSERT INTO games")
    assert "ON CONFLICT (user_id, site, external_id) DO NOTHING" in insert_sql
    assert "RETURNING games.id, games.played_at" in insert_sql
    assert len(params(insert)) == 3 * 14
    delete_sql = sql(delete)
    assert delete_sql.startswith("DELETE FROM games")
    assert "ORDER BY games.played_at DESC, games.id DESC" in delete_sql
    assert 500 in params(delete).values()
    assert USER in params(delete).values()


def test_the_values_stored_are_only_what_the_design_lists(
    store: SyncStore, session: MagicMock
) -> None:
    stored(session, [new()], [])
    session.scalar.return_value = SYNC

    store.save(USER, SYNC, "lichess", [game(0)], 0)

    bound = params(session.execute.call_args.args[0])
    assert {k.rsplit("_m0", 1)[0] for k in bound} == {
        "user_id",
        "site",
        "external_id",
        "played_at",
        "time_class",
        "user_color",
        "result",
        "user_rating",
        "opponent_rating",
        "moves",
        "opening_eco",
        "opening_name",
        "book_exit_ply",
        "book_exit_by",
    }
    assert bound["external_id_m0"] == "live-0"
    assert bound["moves_m0"] == "e2e4 e7e5"
    assert bound["user_id_m0"] == USER
    assert bound["site_m0"] == "lichess"


def test_the_counts_add_what_was_really_stored_not_what_was_sent(
    store: SyncStore, session: MagicMock
) -> None:
    kept, dropped = new(0), new(1)
    stored(session, [kept, dropped], [dropped.id, uuid4()])
    session.scalar.return_value = SYNC

    result = store.save(USER, SYNC, "lichess", [game(0), game(1), game(2)], 7)

    assert result == [kept]

    counts = session.scalar.call_args.args[0]
    text = sql(counts)
    assert "imported_count=(sync_jobs.imported_count + %(imported_count_1)s" in text
    assert "skipped_count=(sync_jobs.skipped_count + %(skipped_count_1)s" in text
    assert "sync_jobs.status = %(status_1)s" in text
    bound = params(counts)
    assert bound["imported_count_1"] == 1
    assert bound["skipped_count_1"] == 7
    assert "running" in bound.values()


def test_a_page_with_no_valid_games_only_adds_to_the_skipped_count(
    store: SyncStore, session: MagicMock
) -> None:
    session.scalar.return_value = SYNC

    store.save(USER, SYNC, "lichess", [], 3)

    session.execute.assert_not_called()
    session.scalars.assert_not_called()
    assert params(session.scalar.call_args.args[0])["imported_count_1"] == 0
    assert params(session.scalar.call_args.args[0])["skipped_count_1"] == 3


def test_a_sync_that_is_gone_or_no_longer_running_stops_the_save(
    store: SyncStore, session: MagicMock
) -> None:
    stored(session, [new()], [])
    session.scalar.return_value = None

    with pytest.raises(SyncGone):
        store.save(USER, SYNC, "lichess", [game(0)], 0)


@pytest.mark.parametrize("kind", [IntegrityError, ProgrammingError, DBAPIError])
def test_a_foreign_key_violation_means_the_account_is_gone(
    store: SyncStore, session: MagicMock, kind: type[DBAPIError]
) -> None:
    session.execute.side_effect = kind("insert", None, Exception({"C": "23503"}))

    with pytest.raises(AccountGone):
        store.save(USER, SYNC, "lichess", [game(0)], 0)


def test_any_other_database_error_is_not_hidden(
    store: SyncStore, session: MagicMock
) -> None:
    error = ProgrammingError("insert", None, Exception({"C": "42501"}))
    session.execute.side_effect = error

    with pytest.raises(ProgrammingError) as caught:
        store.save(USER, SYNC, "lichess", [game(0)], 0)

    assert caught.value is error


def test_finishing_marks_a_running_sync_done_and_stamps_the_account(
    store: SyncStore, session: MagicMock
) -> None:
    session.scalar.return_value = SYNC

    store.finish(USER, SYNC, "chesscom")

    done = session.scalar.call_args.args[0]
    assert "status=%(status)s" in sql(done)
    assert {"done", "running", SYNC, USER} <= set(params(done).values())
    stamp = session.execute.call_args.args[0]
    assert sql(stamp).startswith("UPDATE chess_accounts SET last_synced_at=now()")
    assert {USER, "chesscom"} <= set(params(stamp).values())


def test_finishing_a_sync_that_is_gone_stamps_nothing(
    store: SyncStore, session: MagicMock
) -> None:
    session.scalar.return_value = None

    with pytest.raises(SyncGone):
        store.finish(USER, SYNC, "chesscom")

    session.execute.assert_not_called()


def test_failing_records_the_code_only_on_a_queued_or_running_sync(
    store: SyncStore, session: MagicMock
) -> None:
    store.fail(USER, SYNC, "site_busy")

    statement = session.execute.call_args.args[0]
    text = sql(statement)
    assert "status=%(status)s" in text
    assert "error_code=%(error_code)s" in text
    assert "sync_jobs.status IN (" in text
    bound = params(statement)
    assert bound["status"] == "failed"
    assert bound["error_code"] == "site_busy"
    assert (bound["id_1"], bound["user_id_1"]) == (SYNC, USER)
    assert sorted(bound["status_1"]) == ["queued", "running"]


def test_failing_with_a_site_also_switches_auto_sync_off_for_that_users_account(
    store: SyncStore, session: MagicMock
) -> None:
    store.fail(USER, SYNC, "unknown_username", "chesscom")

    job, account = [call.args[0] for call in session.execute.call_args_list]
    assert sql(job).startswith("UPDATE sync_jobs")
    text = sql(account)
    assert text.startswith(
        "UPDATE chess_accounts SET auto_sync_until=%(auto_sync_until)s"
    )
    assert "chess_accounts.user_id = %(user_id_1)s" in text
    assert "chess_accounts.site = %(site_1)s" in text
    bound = params(account)
    assert bound["auto_sync_until"] is None
    assert (bound["user_id_1"], bound["site_1"]) == (USER, "chesscom")


def test_failing_without_a_site_leaves_the_account_alone(
    store: SyncStore, session: MagicMock
) -> None:
    store.fail(USER, SYNC, "site_busy")

    assert session.execute.call_count == 1


def test_saving_gives_back_the_games_that_are_new_and_still_kept_with_their_time(
    store: SyncStore, session: MagicMock
) -> None:
    older, newer, trimmed = new(0), new(1), new(2)
    stored(session, [older, newer, trimmed], [trimmed.id])
    session.scalar.return_value = SYNC

    result = store.save(USER, SYNC, "lichess", [game(0), game(1), game(2)], 0)

    assert result == [older, newer]
    assert params(session.scalar.call_args.args[0])["imported_count_1"] == 2


def test_a_page_with_no_valid_games_gives_back_nothing(
    store: SyncStore, session: MagicMock
) -> None:
    session.scalar.return_value = SYNC

    assert store.save(USER, SYNC, "lichess", [], 3) == []


def test_each_game_is_saved_with_its_opening_and_where_it_left_the_named_lines(
    store: SyncStore, session: MagicMock
) -> None:
    stored(session, [new(0), new(1)], [])
    session.scalar.return_value = SYNC
    leaves = replace(game(1), moves="e2e4 b7b5", user_color="white")

    store.save(USER, SYNC, "lichess", [game(0), leaves], 0)

    bound = params(session.execute.call_args.args[0])
    assert (bound["opening_eco_m0"], bound["opening_name_m0"]) == (
        "C20",
        "King's Pawn Game",
    )
    assert (bound["book_exit_ply_m0"], bound["book_exit_by_m0"]) == (None, None)
    assert (bound["opening_eco_m1"], bound["book_exit_ply_m1"]) == ("B00", 2)
    assert bound["book_exit_by_m1"] == "opponent"


def untagged(moves: str, color: str = "white") -> SimpleNamespace:
    return SimpleNamespace(id=uuid4(), moves=moves, user_color=color)


def test_tagging_reads_only_the_users_games_that_have_no_opening_name(
    store: SyncStore, session: MagicMock
) -> None:
    session.execute.return_value.all.return_value = []

    store.tag_untagged(USER)

    [read] = session.execute.call_args_list
    statement = read.args[0]
    text = sql(statement)
    assert text.startswith("SELECT games.id, games.moves, games.user_color FROM games")
    assert "games.user_id = " in text
    assert "games.opening_name IS NULL" in text
    assert USER in params(statement).values()


def test_tagging_with_nothing_to_tag_sends_no_update(
    store: SyncStore, session: MagicMock
) -> None:
    session.execute.return_value.all.return_value = []

    store.tag_untagged(USER)

    assert session.execute.call_count == 1


def test_the_tags_go_in_one_update_that_names_the_user_and_each_game(
    store: SyncStore, session: MagicMock
) -> None:
    first, second = untagged("e2e4 e7e5"), untagged("g2g4", "black")
    session.execute.return_value.all.return_value = [first, second]

    store.tag_untagged(USER)

    assert session.execute.call_count == 2
    statement = session.execute.call_args_list[1].args[0]
    text = sql(statement)
    assert text.startswith("UPDATE games SET opening_eco=tags.opening_eco")
    assert "games.id = tags.id AND games.user_id = " in text
    bound = list(params(statement).values())
    assert {first.id, second.id, USER, "C20", "King's Pawn Game"} <= set(bound)
    assert "Grob Opening" in bound


def test_tagging_runs_as_the_user(session: MagicMock) -> None:
    database = FakeDatabase(session)
    session.execute.return_value.all.return_value = []

    SyncStore(database).tag_untagged(USER)  # type: ignore[arg-type]

    assert database.opened_for == [USER]


def test_a_game_that_cannot_be_replayed_is_skipped_and_the_rest_are_tagged(
    store: SyncStore, session: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    good, illegal, null, last = (
        untagged("e2e4 e7e5"),
        untagged("e2e5"),
        untagged("a1a1"),
        untagged("g2g4", "black"),
    )
    session.execute.return_value.all.return_value = [good, illegal, null, last]

    with caplog.at_level(logging.DEBUG):
        store.tag_untagged(USER)

    statement = session.execute.call_args_list[1].args[0]
    bound = list(params(statement).values())
    assert {good.id, last.id} <= set(bound)
    assert {illegal.id, null.id}.isdisjoint(bound)


def test_the_skipped_games_are_one_log_line_with_a_count_and_nothing_about_them(
    store: SyncStore, session: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    bad = [untagged("e2e5"), untagged("a1a1")]
    session.execute.return_value.all.return_value = [untagged("e2e4"), *bad]

    with caplog.at_level(logging.DEBUG):
        store.tag_untagged(USER)

    [line] = [r for r in caplog.records if "skipped" in r.getMessage()]
    assert line.getMessage() == "games skipped when labelling openings count=2"
    for secret in (str(USER), "e2e5", "a1a1", *(str(g.id) for g in bad)):
        assert secret not in caplog.text


def test_when_no_game_can_be_replayed_no_update_is_sent_and_nothing_fails(
    store: SyncStore, session: MagicMock
) -> None:
    session.execute.return_value.all.return_value = [untagged("a1a1")]

    store.tag_untagged(USER)

    assert session.execute.call_count == 1


def test_games_that_can_all_be_replayed_log_nothing(
    store: SyncStore, session: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    session.execute.return_value.all.return_value = [untagged("e2e4")]

    with caplog.at_level(logging.DEBUG):
        store.tag_untagged(USER)

    assert "skipped" not in caplog.text


def test_a_failure_of_the_database_is_not_taken_for_a_game_that_cannot_be_replayed(
    store: SyncStore, session: MagicMock
) -> None:
    session.execute.side_effect = ProgrammingError("select", None, Exception({}))

    with pytest.raises(ProgrammingError):
        store.tag_untagged(USER)
