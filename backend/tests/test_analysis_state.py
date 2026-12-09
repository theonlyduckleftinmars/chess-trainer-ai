from datetime import timedelta

from sqlalchemy.dialects import postgresql

from app import analysis_state

DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]


def test_queued_reviews_die_after_six_hours_and_running_ones_after_twenty_minutes() -> (
    None
):
    compiled = analysis_state.DEAD.compile(dialect=DIALECT)

    assert " ".join(str(compiled).split()) == (
        "games.analysis_status = %(analysis_status_1)s::VARCHAR "
        "AND games.analysis_started_at < now() - %(now_1)s "
        "OR games.analysis_status = %(analysis_status_2)s::VARCHAR "
        "AND games.analysis_started_at < now() - %(now_2)s"
    )
    assert compiled.params == {
        "analysis_status_1": "queued",
        "now_1": timedelta(hours=6),
        "analysis_status_2": "running",
        "now_2": timedelta(minutes=20),
    }
