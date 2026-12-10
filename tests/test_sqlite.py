"""Testes unitários para a camada de persistência SQLite de transações."""

from pathlib import Path
import sqlite3

import pandas as pd
import pytest

from src.parser.nubank import parse_nubank_dataframe
from src.schema import STANDARD_COLUMNS, create_empty_transactions_dataframe
from src.storage.sqlite import init_database, load_transactions, save_transactions


def _sample_transactions_dataframe() -> pd.DataFrame:
    """Cria um DataFrame padronizado fictício para uso nos testes."""
    return pd.DataFrame(
        {
            "identifier": pd.Series(["id-001", "id-002", "id-003"], dtype="str"),
            "transaction_date": pd.to_datetime(
                ["2026-03-05", "2026-03-10", "2026-03-18"],
                format="%Y-%m-%d",
            ),
            "value_in_cents": pd.Series([500000, -4590, -12990], dtype="int64"),
            "description": pd.Series(
                [
                    "Salário Empresa Fictícia",
                    "Padaria Pão Quente",
                    "Supermercado Central",
                ],
                dtype="str",
            ),
            "category": pd.Series(["Receita", "Alimentação", ""], dtype="str"),
        }
    )


class TestInitDatabase:
    """Testes para criação do arquivo SQLite e estrutura da tabela."""

    def test_creates_parent_directories_and_primary_key_schema(
        self, tmp_path: Path
    ) -> None:
        db_path = tmp_path / "nested" / "dir" / "transactions.db"

        init_database(db_path)

        assert db_path.is_file()
        with sqlite3.connect(db_path) as conn:
            columns = conn.execute("PRAGMA table_info(transactions)").fetchall()

        # PRAGMA table_info: (cid, name, type, notnull, dflt_value, pk)
        column_names = [col[1] for col in columns]
        pk_columns = [col[1] for col in columns if col[5] == 1]
        assert tuple(column_names) == STANDARD_COLUMNS
        assert pk_columns == ["identifier"]

    def test_is_idempotent_without_losing_existing_records(
        self, tmp_path: Path
    ) -> None:
        db_path = tmp_path / "gastos.db"
        df = _sample_transactions_dataframe()
        save_transactions(df, db_path)

        init_database(db_path)
        loaded = load_transactions(db_path)

        assert len(loaded) == 3


class TestSaveAndLoadTransactions:
    """Testes de escrita, leitura e fidelidade de tipos no SQLite."""

    def test_roundtrip_preserves_values_columns_and_dtypes(
        self, tmp_path: Path
    ) -> None:
        db_path = tmp_path / "gastos.db"
        original_df = _sample_transactions_dataframe()

        affected = save_transactions(original_df, db_path)
        loaded_df = load_transactions(db_path)

        assert affected == 3
        assert tuple(loaded_df.columns) == STANDARD_COLUMNS
        assert pd.api.types.is_string_dtype(loaded_df["identifier"])
        assert pd.api.types.is_datetime64_any_dtype(loaded_df["transaction_date"])
        assert pd.api.types.is_integer_dtype(loaded_df["value_in_cents"])
        assert pd.api.types.is_string_dtype(loaded_df["description"])
        assert pd.api.types.is_string_dtype(loaded_df["category"])

        pd.testing.assert_frame_equal(loaded_df, original_df, check_dtype=False)
        assert loaded_df["value_in_cents"].tolist() == [500000, -4590, -12990]
        assert loaded_df["transaction_date"].tolist() == [
            pd.Timestamp("2026-03-05"),
            pd.Timestamp("2026-03-10"),
            pd.Timestamp("2026-03-18"),
        ]

    def test_loading_nonexistent_database_returns_empty_without_creating_file(
        self, tmp_path: Path
    ) -> None:
        db_path = tmp_path / "ainda_nao_existe.db"

        loaded_df = load_transactions(db_path)

        assert not db_path.exists()
        assert loaded_df.empty
        assert tuple(loaded_df.columns) == STANDARD_COLUMNS
        assert pd.api.types.is_datetime64_any_dtype(loaded_df["transaction_date"])
        assert pd.api.types.is_integer_dtype(loaded_df["value_in_cents"])

    def test_loading_initialized_empty_database_returns_empty_standard_dataframe(
        self, tmp_path: Path
    ) -> None:
        db_path = tmp_path / "vazio.db"
        init_database(db_path)

        loaded_df = load_transactions(db_path)

        assert loaded_df.empty
        assert tuple(loaded_df.columns) == STANDARD_COLUMNS

    def test_saving_empty_dataframe_returns_zero_affected_rows(
        self, tmp_path: Path
    ) -> None:
        db_path = tmp_path / "vazio.db"
        empty_df = create_empty_transactions_dataframe()

        affected = save_transactions(empty_df, db_path)

        assert affected == 0
        assert load_transactions(db_path).empty


class TestDeduplicationAndCategoryPreservation:
    """Testes de deduplicação por identifier e proteção de categorias já salvas."""

    def test_preserves_existing_category_when_reimporting_overlapping_csv(
        self, tmp_path: Path
    ) -> None:
        db_path = tmp_path / "gastos.db"

        # Extrato 1 já categorizado (ex.: via regras ou LLM)
        first_batch = parse_nubank_dataframe(
            pd.DataFrame(
                {
                    "Data": ["10/03/2026", "12/03/2026"],
                    "Valor": ["-38.90", "-24.00"],
                    "Identificador": ["id-padaria", "id-uber"],
                    "Descrição": ["Padaria Pão Quente", "Uber Viagem"],
                }
            )
        )
        first_batch["category"] = pd.Series(
            ["Alimentação", "Transporte"], dtype="str"
        )
        assert save_transactions(first_batch, db_path) == 2

        # Extrato 2 sobreposto: traz 'id-uber' novamente sem categoria ("") + 'id-cinema' novo
        second_batch = parse_nubank_dataframe(
            pd.DataFrame(
                {
                    "Data": ["12/03/2026", "15/03/2026"],
                    "Valor": ["-24.00", "-45.00"],
                    "Identificador": ["id-uber", "id-cinema"],
                    "Descrição": ["Uber Viagem", "Cinema Shopping"],
                }
            )
        )
        affected = save_transactions(second_batch, db_path)

        # Apenas 'id-cinema' foi inserido; 'id-uber' manteve 'Transporte'
        assert affected == 1
        loaded = load_transactions(db_path)
        assert len(loaded) == 3

        categories_by_id = dict(zip(loaded["identifier"], loaded["category"]))
        assert categories_by_id == {
            "id-padaria": "Alimentação",
            "id-uber": "Transporte",
            "id-cinema": "",
        }

    def test_updates_previously_uncategorized_transaction_without_overwrite_flag(
        self, tmp_path: Path
    ) -> None:
        db_path = tmp_path / "gastos.db"
        raw_imported = parse_nubank_dataframe(
            pd.DataFrame(
                {
                    "Data": ["20/03/2026"],
                    "Valor": ["-150.00"],
                    "Identificador": ["id-energia"],
                    "Descrição": ["Conta de Luz"],
                }
            )
        )
        assert save_transactions(raw_imported, db_path) == 1

        # Posteriormente o categorizador preenche a categoria e salva de volta
        categorized = load_transactions(db_path)
        categorized["category"] = pd.Series(["Moradia"], dtype="str")
        affected = save_transactions(categorized, db_path)

        assert affected == 1
        reloaded = load_transactions(db_path)
        assert reloaded.loc[0, "category"] == "Moradia"

    def test_does_not_overwrite_non_empty_category_unless_explicitly_requested(
        self, tmp_path: Path
    ) -> None:
        db_path = tmp_path / "gastos.db"
        df = pd.DataFrame(
            {
                "identifier": pd.Series(["id-001"], dtype="str"),
                "transaction_date": pd.to_datetime(["2026-03-01"], format="%Y-%m-%d"),
                "value_in_cents": pd.Series([-5000], dtype="int64"),
                "description": pd.Series(["Loja Genérica"], dtype="str"),
                "category": pd.Series(["Outros"], dtype="str"),
            }
        )
        save_transactions(df, db_path)

        reclassified = df.copy()
        reclassified["category"] = pd.Series(["Lazer"], dtype="str")

        # Por padrão não sobrescreve categoria já preenchida
        assert save_transactions(reclassified, db_path) == 0
        assert load_transactions(db_path).loc[0, "category"] == "Outros"

        # Com overwrite_categories=True atualiza explicitamente
        assert (
            save_transactions(reclassified, db_path, overwrite_categories=True) == 1
        )
        assert load_transactions(db_path).loc[0, "category"] == "Lazer"


class TestValidationOnSave:
    """Testes de validação de schema e tipos ao persistir transações."""

    def test_rejects_missing_standard_columns(self, tmp_path: Path) -> None:
        db_path = tmp_path / "gastos.db"
        invalid_df = pd.DataFrame({"identifier": ["id-1"]})

        with pytest.raises(ValueError, match="Colunas do modelo interno ausentes"):
            save_transactions(invalid_df, db_path)

    def test_rejects_float_in_value_in_cents(self, tmp_path: Path) -> None:
        db_path = tmp_path / "gastos.db"
        invalid_df = _sample_transactions_dataframe()
        invalid_df["value_in_cents"] = [5000.0, -45.9, -129.9]

        with pytest.raises(TypeError, match="value_in_cents"):
            save_transactions(invalid_df, db_path)

    def test_rejects_non_datetime_transaction_date(self, tmp_path: Path) -> None:
        db_path = tmp_path / "gastos.db"
        invalid_df = _sample_transactions_dataframe()
        invalid_df["transaction_date"] = ["2026-03-05", "2026-03-10", "2026-03-18"]

        with pytest.raises(TypeError, match="transaction_date"):
            save_transactions(invalid_df, db_path)

    def test_rejects_empty_identifier(self, tmp_path: Path) -> None:
        db_path = tmp_path / "gastos.db"
        invalid_df = _sample_transactions_dataframe()
        invalid_df.loc[0, "identifier"] = "   "

        with pytest.raises(ValueError, match="identifier"):
            save_transactions(invalid_df, db_path)
