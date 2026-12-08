import pytest
from sqlalchemy import Engine, Inspector, Table, inspect

from app.models import Base


@pytest.fixture(scope="module")
def inspector(admin_engine: Engine) -> Inspector:
    return inspect(admin_engine)


def test_the_models_and_the_database_have_the_same_tables(inspector: Inspector) -> None:
    assert set(inspector.get_table_names(schema="public")) == set(Base.metadata.tables)


@pytest.mark.parametrize("name", sorted(Base.metadata.tables))
def test_each_model_has_the_columns_types_and_nullability_of_its_table(
    admin_engine: Engine, inspector: Inspector, name: str
) -> None:
    dialect = admin_engine.dialect
    model: Table = Base.metadata.tables[name]
    real = {c["name"]: c for c in inspector.get_columns(name, schema="public")}

    assert set(model.columns.keys()) == set(real)
    for column in model.columns:
        assert column.type.compile(dialect=dialect) == real[column.name][
            "type"
        ].compile(dialect=dialect), column.name
        assert column.nullable == real[column.name]["nullable"], column.name
        assert (column.server_default is not None) == (
            real[column.name]["default"] is not None
        ), column.name


@pytest.mark.parametrize("name", sorted(Base.metadata.tables))
def test_each_model_has_the_primary_key_and_in_schema_foreign_keys_of_its_table(
    inspector: Inspector, name: str
) -> None:
    model: Table = Base.metadata.tables[name]
    in_schema = [
        fk
        for fk in inspector.get_foreign_keys(name, schema="public")
        if fk["referred_schema"] in (None, "public")
    ]

    assert [c.name for c in model.primary_key.columns] == inspector.get_pk_constraint(
        name, schema="public"
    )["constrained_columns"]
    assert sorted(
        (
            [c.parent.name for c in fk.elements],
            fk.referred_table.name,
            [c.column.name for c in fk.elements],
            fk.ondelete,
        )
        for fk in model.foreign_key_constraints
    ) == sorted(
        (
            fk["constrained_columns"],
            fk["referred_table"],
            fk["referred_columns"],
            fk["options"]["ondelete"],
        )
        for fk in in_schema
    )
