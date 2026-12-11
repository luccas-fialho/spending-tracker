"""Testes unitários para filtragem e agregação mensal de gastos em pandas."""

import pandas as pd
import pytest

from src.analytics.monthly import (
    AVAILABLE_MONTHS_COLUMNS,
    CATEGORY_SUMMARY_COLUMNS,
    aggregate_monthly_expenses_by_category,
    compute_daily_cumulative_expense,
    compute_monthly_cash_flow,
    extract_available_months,
    filter_transactions_by_month,
    previous_year_month,
    validate_category_summary_dataframe,
)
from src.schema import STANDARD_COLUMNS, create_empty_transactions_dataframe


def _sample_multi_month_transactions() -> pd.DataFrame:
    """Cria transações fictícias distribuídas em múltiplos meses para testes."""
    return pd.DataFrame(
        {
            "identifier": pd.Series(
                [
                    "id-fev-1",
                    "id-mar-salario",
                    "id-mar-ifood",
                    "id-mar-mercado",
                    "id-mar-estorno-ifood",
                    "id-mar-uber",
                    "id-mar-compra-devolvida",
                    "id-mar-estorno-total",
                    "id-mar-sem-cat",
                ],
                dtype="str",
            ),
            "transaction_date": pd.to_datetime(
                [
                    "2026-02-25",
                    "2026-03-01",
                    "2026-03-05",
                    "2026-03-10",
                    "2026-03-11",
                    "2026-03-15",
                    "2026-03-20",
                    "2026-03-21",
                    "2026-03-28",
                ],
                format="%Y-%m-%d",
            ),
            "value_in_cents": pd.Series(
                [
                    -8000,    # Fev: Alimentação
                    500000,   # Mar: Receita (+R$ 5.000,00) -> saldo positivo, não entra em gasto
                    -5000,    # Mar: Alimentação (-R$ 50,00)
                    -20000,   # Mar: Alimentação (-R$ 200,00)
                    1500,     # Mar: Alimentação (+R$ 15,00 estorno) -> líquido -23500
                    -4590,    # Mar: Transporte (-R$ 45,90)
                    -10000,   # Mar: Compras (-R$ 100,00)
                    10000,    # Mar: Compras (+R$ 100,00 reembolso integral) -> líquido 0
                    -1999,    # Mar: sem categoria ("") -> cai em "Outros"
                ],
                dtype="int64",
            ),
            "description": pd.Series(
                [
                    "Mercado Fevereiro",
                    "Salário Mensal",
                    "iFood Jantar",
                    "Supermercado Central",
                    "Estorno parcial iFood",
                    "Uber Aeroporto",
                    "Loja Online",
                    "Estorno Loja Online",
                    "Despesa avulsa",
                ],
                dtype="str",
            ),
            "category": pd.Series(
                [
                    "Alimentação",
                    "Receita",
                    "Alimentação",
                    "Alimentação",
                    "Alimentação",
                    "Transporte",
                    "Compras",
                    "Compras",
                    "",
                ],
                dtype="str",
            ),
        }
    )


class TestExtractAvailableMonths:
    """Testes para extração dos meses disponíveis a partir das datas das transações."""

    def test_extracts_unique_sorted_months_chronologically(self) -> None:
        df = pd.DataFrame(
            {
                "identifier": pd.Series(["id-1", "id-2", "id-3", "id-4"], dtype="str"),
                "transaction_date": pd.to_datetime(
                    ["2026-04-10", "2025-12-30", "2026-03-01", "2026-03-25"],
                    format="%Y-%m-%d",
                ),
                "value_in_cents": pd.Series([-1000, -2000, -3000, -4000], dtype="int64"),
                "description": pd.Series(["A", "B", "C", "D"], dtype="str"),
                "category": pd.Series(["Outros", "Outros", "Outros", "Outros"], dtype="str"),
            }
        )

        months_df = extract_available_months(df)

        assert tuple(months_df.columns) == AVAILABLE_MONTHS_COLUMNS
        assert months_df["year"].tolist() == [2025, 2026, 2026]
        assert months_df["month"].tolist() == [12, 3, 4]
        assert months_df["month_label"].tolist() == ["2025-12", "2026-03", "2026-04"]
        assert pd.api.types.is_integer_dtype(months_df["year"])
        assert pd.api.types.is_integer_dtype(months_df["month"])
        assert pd.api.types.is_string_dtype(months_df["month_label"])

    def test_empty_dataframe_returns_empty_months_schema(self) -> None:
        months_df = extract_available_months(create_empty_transactions_dataframe())

        assert months_df.empty
        assert tuple(months_df.columns) == AVAILABLE_MONTHS_COLUMNS


class TestFilterTransactionsByMonth:
    """Testes para filtragem pura de transações pelo mês de referência."""

    def test_filters_only_requested_month_without_mutating_input(self) -> None:
        df = _sample_multi_month_transactions()
        original_copy = df.copy(deep=True)

        march_df = filter_transactions_by_month(df, year=2026, month=3)

        pd.testing.assert_frame_equal(df, original_copy)
        assert tuple(march_df.columns) == STANDARD_COLUMNS
        assert len(march_df) == 8
        assert (march_df["transaction_date"].dt.year == 2026).all()
        assert (march_df["transaction_date"].dt.month == 3).all()
        assert march_df.index.tolist() == list(range(8))

    def test_returns_empty_standard_dataframe_when_month_has_no_records(self) -> None:
        df = _sample_multi_month_transactions()

        january_df = filter_transactions_by_month(df, 2026, 1)

        assert january_df.empty
        assert tuple(january_df.columns) == STANDARD_COLUMNS

    @pytest.mark.parametrize(("bad_year", "bad_month"), [(2026, 0), (2026, 13), (1800, 3)])
    def test_rejects_out_of_range_year_or_month(
        self, bad_year: int, bad_month: int
    ) -> None:
        df = create_empty_transactions_dataframe()
        with pytest.raises(ValueError):
            filter_transactions_by_month(df, bad_year, bad_month)

    @pytest.mark.parametrize(("bad_year", "bad_month"), [(True, 3), (2026, False), (2026.0, 3)])
    def test_rejects_non_integer_or_bool_year_month(
        self, bad_year: object, bad_month: object
    ) -> None:
        df = create_empty_transactions_dataframe()
        with pytest.raises(TypeError):
            filter_transactions_by_month(df, bad_year, bad_month)  # type: ignore[arg-type]


class TestAggregateMonthlyExpensesByCategory:
    """Testes de agregação mensal em centavos inteiros preservando gasto líquido."""

    def test_aggregates_net_expenses_in_exact_integer_cents_sorted_descending(
        self,
    ) -> None:
        df = _sample_multi_month_transactions()

        summary = aggregate_monthly_expenses_by_category(df, year=2026, month=3)

        assert tuple(summary.columns) == CATEGORY_SUMMARY_COLUMNS
        assert pd.api.types.is_string_dtype(summary["category"])
        assert pd.api.types.is_integer_dtype(summary["net_expense_in_cents"])
        assert pd.api.types.is_integer_dtype(summary["transaction_count"])

        # Alimentação: -5000 -20000 +1500 = -23500 -> gasto líquido 23500 (3 transações)
        # Transporte: -4590 -> gasto líquido 4590 (1 transação)
        # "": mapeado para "Outros" -> gasto líquido 1999 (1 transação)
        # Receita (+500000) e Compras (-10000 + 10000 = 0) NÃO entram como gasto líquido
        assert summary["category"].tolist() == ["Alimentação", "Transporte", "Outros"]
        assert summary["net_expense_in_cents"].tolist() == [23500, 4590, 1999]
        assert summary["transaction_count"].tolist() == [3, 1, 1]

    def test_deterministic_alphabetical_tie_break_on_equal_expense(self) -> None:
        df = pd.DataFrame(
            {
                "identifier": pd.Series(["id-1", "id-2"], dtype="str"),
                "transaction_date": pd.to_datetime(
                    ["2026-03-01", "2026-03-02"], format="%Y-%m-%d"
                ),
                "value_in_cents": pd.Series([-5000, -5000], dtype="int64"),
                "description": pd.Series(["Uber", "Netflix"], dtype="str"),
                "category": pd.Series(["Transporte", "Lazer"], dtype="str"),
            }
        )

        summary = aggregate_monthly_expenses_by_category(df, 2026, 3)

        assert summary["category"].tolist() == ["Lazer", "Transporte"]
        assert summary["net_expense_in_cents"].tolist() == [5000, 5000]

    def test_returns_empty_summary_when_month_has_only_income_or_no_records(
        self,
    ) -> None:
        income_only_df = pd.DataFrame(
            {
                "identifier": pd.Series(["id-sal"], dtype="str"),
                "transaction_date": pd.to_datetime(["2026-03-05"], format="%Y-%m-%d"),
                "value_in_cents": pd.Series([400000], dtype="int64"),
                "description": pd.Series(["Salário"], dtype="str"),
                "category": pd.Series(["Receita"], dtype="str"),
            }
        )

        summary = aggregate_monthly_expenses_by_category(income_only_df, 2026, 3)

        assert summary.empty
        assert tuple(summary.columns) == CATEGORY_SUMMARY_COLUMNS
        assert pd.api.types.is_integer_dtype(summary["net_expense_in_cents"])

    def test_validate_category_summary_rejects_float_or_non_positive_values(
        self,
    ) -> None:
        float_summary = pd.DataFrame(
            {
                "category": ["Alimentação"],
                "net_expense_in_cents": [23500.0],
                "transaction_count": [2],
            }
        )
        with pytest.raises(TypeError, match="net_expense_in_cents"):
            validate_category_summary_dataframe(float_summary)

        negative_summary = pd.DataFrame(
            {
                "category": pd.Series(["Alimentação"], dtype="str"),
                "net_expense_in_cents": pd.Series([-100], dtype="int64"),
                "transaction_count": pd.Series([1], dtype="int64"),
            }
        )
        with pytest.raises(ValueError, match="positivos"):
            validate_category_summary_dataframe(negative_summary)


class TestDailyCumulativeAndCashFlow:
    """Série acumulada diária, entradas/saídas e mês anterior."""

    def test_cumulative_series_ends_at_monthly_total_and_fills_gaps(self) -> None:
        df = _sample_multi_month_transactions()
        daily = compute_daily_cumulative_expense(df, year=2026, month=3)
        summary = aggregate_monthly_expenses_by_category(df, year=2026, month=3)

        assert daily["day"].tolist() == list(range(1, 29))
        assert daily["cumulative_net_expense_in_cents"].dtype == "int64"
        # Receita (saldo positivo) e Compras (líquido zero) ficam de fora
        assert int(daily["cumulative_net_expense_in_cents"].iloc[-1]) == int(
            summary["net_expense_in_cents"].sum()
        )
        by_day = dict(zip(daily["day"], daily["cumulative_net_expense_in_cents"]))
        assert by_day[1] == 0
        assert by_day[5] == 5000
        assert by_day[9] == 5000  # dia sem movimento repete o acumulado
        assert by_day[11] == 23500  # estorno abate o acumulado

    def test_empty_month_returns_empty_series(self) -> None:
        daily = compute_daily_cumulative_expense(
            _sample_multi_month_transactions(), year=2026, month=7
        )
        assert daily.empty
        assert list(daily.columns) == ["day", "cumulative_net_expense_in_cents"]

    def test_cash_flow_sums_raw_inflow_and_outflow(self) -> None:
        inflow, outflow = compute_monthly_cash_flow(
            _sample_multi_month_transactions(), year=2026, month=3
        )
        assert inflow == 500000 + 1500 + 10000
        assert outflow == 5000 + 20000 + 4590 + 10000 + 1999
        assert compute_monthly_cash_flow(
            _sample_multi_month_transactions(), year=2026, month=7
        ) == (0, 0)

    @pytest.mark.parametrize(
        ("year", "month", "expected"),
        [(2026, 3, (2026, 2)), (2026, 1, (2025, 12))],
    )
    def test_previous_year_month(
        self, year: int, month: int, expected: tuple[int, int]
    ) -> None:
        assert previous_year_month(year, month) == expected
