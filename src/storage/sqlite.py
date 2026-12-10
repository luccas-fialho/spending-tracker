"""Camada de persistência local em SQLite para armazenamento de DataFrames."""

from contextlib import closing
from pathlib import Path
import sqlite3

import pandas as pd

from src.schema import (
    STANDARD_COLUMNS,
    create_empty_transactions_dataframe,
    validate_transactions_dataframe,
)

_CREATE_TRANSACTIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS transactions (
    identifier TEXT PRIMARY KEY,
    transaction_date TEXT NOT NULL,
    value_in_cents INTEGER NOT NULL,
    description TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT ''
)
"""

_UPSERT_PRESERVE_CATEGORY_SQL = """
INSERT INTO transactions (
    identifier,
    transaction_date,
    value_in_cents,
    description,
    category
)
VALUES (?, ?, ?, ?, ?)
ON CONFLICT(identifier) DO UPDATE SET
    category = excluded.category
WHERE transactions.category = '' AND excluded.category != ''
"""

_UPSERT_OVERWRITE_CATEGORY_SQL = """
INSERT INTO transactions (
    identifier,
    transaction_date,
    value_in_cents,
    description,
    category
)
VALUES (?, ?, ?, ?, ?)
ON CONFLICT(identifier) DO UPDATE SET
    category = excluded.category
WHERE excluded.category != '' AND transactions.category != excluded.category
"""

_SELECT_ALL_TRANSACTIONS_SQL = """
SELECT
    identifier,
    transaction_date,
    value_in_cents,
    description,
    category
FROM transactions
ORDER BY transaction_date ASC, rowid ASC
"""


def _resolve_db_target(db_path: str | Path) -> str | Path:
    """Normaliza o destino do banco, tratando ':memory:' separadamente de caminhos."""
    if str(db_path) == ":memory:":
        return ":memory:"
    return Path(db_path)


def init_database(db_path: str | Path) -> None:
    """Cria o arquivo SQLite (e diretórios pais) e garante a tabela ``transactions``."""
    target = _resolve_db_target(db_path)
    if isinstance(target, Path):
        target.parent.mkdir(parents=True, exist_ok=True)

    with closing(sqlite3.connect(target)) as conn, conn:
        conn.execute(_CREATE_TRANSACTIONS_TABLE_SQL)


def save_transactions(
    df: pd.DataFrame,
    db_path: str | Path,
    *,
    overwrite_categories: bool = False,
) -> int:
    """Persiste um DataFrame padronizado no SQLite com deduplicação por ``identifier``.

    Por padrão (``overwrite_categories=False``), transações novas são inseridas e
    transações existentes sem categoria (``''``) recebem a nova categoria caso ela
    esteja preenchida, mas categorias já existentes nunca são sobrescritas — evitando
    perder classificações prévias do LLM ao reimportar extratos sobrepostos.

    Retorna a quantidade de linhas efetivamente inseridas ou atualizadas.
    """
    validate_transactions_dataframe(df)
    init_database(db_path)

    if df.empty:
        return 0

    deduplicated = df.loc[:, list(STANDARD_COLUMNS)].drop_duplicates(
        subset=["identifier"],
        keep="first",
    )

    formatted_dates = deduplicated["transaction_date"].dt.strftime("%Y-%m-%d")
    rows = [
        (
            str(identifier).strip(),
            str(date_str),
            int(cents),
            str(description),
            str(category).strip(),
        )
        for identifier, date_str, cents, description, category in zip(
            deduplicated["identifier"],
            formatted_dates,
            deduplicated["value_in_cents"],
            deduplicated["description"],
            deduplicated["category"],
        )
    ]

    upsert_sql = (
        _UPSERT_OVERWRITE_CATEGORY_SQL
        if overwrite_categories
        else _UPSERT_PRESERVE_CATEGORY_SQL
    )

    target = _resolve_db_target(db_path)
    with closing(sqlite3.connect(target)) as conn, conn:
        changes_before = conn.total_changes
        conn.executemany(upsert_sql, rows)
        return conn.total_changes - changes_before


def load_transactions(db_path: str | Path) -> pd.DataFrame:
    """Carrega todas as transações do SQLite devolvendo um DataFrame padronizado."""
    target = _resolve_db_target(db_path)
    if isinstance(target, Path) and not target.is_file():
        return create_empty_transactions_dataframe()

    with closing(sqlite3.connect(target)) as conn:
        table_exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'transactions'"
        ).fetchone()
        if table_exists is None:
            return create_empty_transactions_dataframe()

        rows = conn.execute(_SELECT_ALL_TRANSACTIONS_SQL).fetchall()

    if not rows:
        return create_empty_transactions_dataframe()

    identifiers, dates, cents, descriptions, categories = zip(*rows)
    return pd.DataFrame(
        {
            "identifier": pd.Series(identifiers, dtype="str"),
            "transaction_date": pd.to_datetime(
                list(dates),
                format="%Y-%m-%d",
                errors="raise",
            ),
            "value_in_cents": pd.Series(cents, dtype="int64"),
            "description": pd.Series(descriptions, dtype="str"),
            "category": pd.Series(categories, dtype="str"),
        }
    )
