"""Testes unitários para formatação monetária BRL e gráficos mensais em Plotly."""

import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import pytest

from src.analytics.monthly import (
    aggregate_monthly_expenses_by_category,
    compute_daily_cumulative_expense,
    create_empty_daily_cumulative_dataframe,
)
from src.categorizer.hybrid import categorize_transactions
from src.categorizer.rules import load_rules_from_json
from src.charts.monthly import (
    PACE_CURRENT_COLOR,
    PACE_PREVIOUS_COLOR,
    create_monthly_pace_chart,
    format_cents_as_brl,
    format_month_reference,
)
from src.parser.nubank import load_nubank_csv
from src.storage.sqlite import load_transactions, save_transactions


def _daily(values: list[int]) -> pd.DataFrame:
    """Cria série diária acumulada fictícia a partir do dia 1."""
    return pd.DataFrame(
        {
            "day": pd.Series(range(1, len(values) + 1), dtype="int64"),
            "cumulative_net_expense_in_cents": pd.Series(values, dtype="int64"),
        }
    )


class TestFormattingHelpers:
    """Testes para formatação exata de centavos em Real (R$) e mês de referência."""

    @pytest.mark.parametrize(
        ("cents", "expected_brl"),
        [
            (0, "R$ 0,00"),
            (5, "R$ 0,05"),
            (29, "R$ 0,29"),
            (23500, "R$ 235,00"),
            (123456, "R$ 1.234,56"),
            (100000000, "R$ 1.000.000,00"),
            (-4590, "-R$ 45,90"),
        ],
    )
    def test_formats_integer_cents_as_brl_without_float(
        self, cents: int, expected_brl: str
    ) -> None:
        assert format_cents_as_brl(cents) == expected_brl

    @pytest.mark.parametrize("bad_value", [19.90, True, False, "100"])
    def test_rejects_float_bool_and_non_integers(self, bad_value: object) -> None:
        with pytest.raises(TypeError):
            format_cents_as_brl(bad_value)  # type: ignore[arg-type]

    def test_formats_portuguese_month_reference(self) -> None:
        assert format_month_reference(2026, 1) == "Janeiro/2026"
        assert format_month_reference(2026, 3) == "Março/2026"
        assert format_month_reference(2026, 12) == "Dezembro/2026"


class TestMonthlyPaceChart:
    """Testes da linha de gasto acumulado do mês comparada ao mês anterior."""

    def test_current_month_highlighted_and_previous_in_gray(self) -> None:
        fig = create_monthly_pace_chart(
            _daily([0, 1500, 1500, 23500]),
            year=2026,
            month=3,
            previous_df=_daily([1000, 1000, 9000]),
        )

        assert isinstance(fig, go.Figure)
        previous_trace, current_trace = fig.data
        assert previous_trace.name == "Fevereiro"
        assert current_trace.name == "Março"
        assert current_trace.line.color == PACE_CURRENT_COLOR
        assert previous_trace.line.color == PACE_PREVIOUS_COLOR
        assert list(current_trace.y) == [0, 1500, 1500, 23500]
        assert list(current_trace.customdata)[-1] == "R$ 235,00"
        assert current_trace.line.shape == "hv"
        assert fig.layout.xaxis.fixedrange and fig.layout.yaxis.fixedrange

        serialized = json.loads(fig.to_json())
        assert "data" in serialized and "layout" in serialized

    def test_january_compares_with_december(self) -> None:
        fig = create_monthly_pace_chart(
            _daily([100]), year=2026, month=1, previous_df=_daily([200])
        )
        assert [trace.name for trace in fig.data] == ["Dezembro", "Janeiro"]

    def test_empty_month_renders_message_without_traces(self) -> None:
        fig = create_monthly_pace_chart(
            create_empty_daily_cumulative_dataframe(), year=2026, month=3
        )
        assert len(fig.data) == 0
        assert any("Nenhum gasto" in ann.text for ann in fig.layout.annotations)

    def test_rejects_non_integer_series(self) -> None:
        bad = _daily([1, 2])
        bad["cumulative_net_expense_in_cents"] = [1.0, 2.0]
        with pytest.raises(TypeError):
            create_monthly_pace_chart(bad, year=2026, month=3)


class TestCorePipeline:
    """Fluxo completo: CSV -> SQLite -> categorização -> agregação -> gráfico."""

    def test_full_core_pipeline_csv_to_sqlite_to_categorizer_to_plotly(
        self, tmp_path: Path
    ) -> None:
        csv_path = tmp_path / "nubank_marco_2026.csv"
        csv_path.write_text(
            "Data,Valor,Identificador,Descrição\n"
            "02/03/2026,4500.00,uuid-1,Transferência recebida - Salário\n"
            "08/03/2026,-62.40,uuid-2,Compra no débito - iFood\n"
            "12/03/2026,-28.50,uuid-3,Compra no débito - Uber\n"
            "19/03/2026,-137.60,uuid-4,Compra no débito - Supermercado Bairro\n"
            "25/03/2026,-39.90,uuid-5,Assinatura Netflix\n",
            encoding="utf-8",
        )
        db_path = tmp_path / "gastos.db"
        rules_path = Path(__file__).resolve().parents[1] / "config" / "categories.json"

        # 1. Ingestão CSV -> 2. SQLite -> 3. Categorização Híbrida -> 4. Agregação -> 5. Gráficos
        imported_df = load_nubank_csv(csv_path)
        save_transactions(imported_df, db_path)

        rules = load_rules_from_json(rules_path)
        categorized_df = categorize_transactions(load_transactions(db_path), rules)
        save_transactions(categorized_df, db_path)

        summary_df = aggregate_monthly_expenses_by_category(
            load_transactions(db_path),
            year=2026,
            month=3,
        )
        daily_df = compute_daily_cumulative_expense(
            load_transactions(db_path), year=2026, month=3
        )
        pace_fig = create_monthly_pace_chart(daily_df, year=2026, month=3)

        assert summary_df["category"].tolist() == ["Alimentação", "Lazer", "Transporte"]
        assert summary_df["net_expense_in_cents"].tolist() == [20000, 3990, 2850]
        # Último ponto da linha acumulada = total do mês (R$ 268,40)
        assert list(pace_fig.data[0].y)[-1] == 26840
        assert list(pace_fig.data[0].customdata)[-1] == "R$ 268,40"
