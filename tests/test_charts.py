"""Testes unitários para formatação monetária BRL e gráficos mensais em Plotly."""

import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import pytest

from src.analytics.monthly import aggregate_monthly_expenses_by_category
from src.categorizer.hybrid import categorize_transactions
from src.categorizer.rules import load_rules_from_json
from src.charts.monthly import (
    create_monthly_category_bar_chart,
    create_monthly_category_donut_chart,
    format_cents_as_brl,
    format_month_reference,
)
from src.parser.nubank import load_nubank_csv
from src.storage.sqlite import load_transactions, save_transactions


def _sample_category_summary() -> pd.DataFrame:
    """Cria um resumo mensal agregado fictício para testes dos gráficos."""
    return pd.DataFrame(
        {
            "category": pd.Series(["Alimentação", "Transporte", "Lazer"], dtype="str"),
            "net_expense_in_cents": pd.Series([23500, 4590, 1999], dtype="int64"),
            "transaction_count": pd.Series([3, 2, 1], dtype="int64"),
        }
    )


def _empty_category_summary() -> pd.DataFrame:
    """Cria um resumo mensal vazio."""
    return pd.DataFrame(
        {
            "category": pd.Series(dtype="str"),
            "net_expense_in_cents": pd.Series(dtype="int64"),
            "transaction_count": pd.Series(dtype="int64"),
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


class TestMonthlyCategoryCharts:
    """Testes para construção das figuras interativas Plotly (barras e rosca)."""

    def test_bar_chart_contains_exact_integer_cents_and_brl_labels(self) -> None:
        summary_df = _sample_category_summary()

        fig = create_monthly_category_bar_chart(summary_df, year=2026, month=3)

        assert isinstance(fig, go.Figure)
        assert len(fig.data) == 1
        bar_trace = fig.data[0]
        assert isinstance(bar_trace, go.Bar)

        assert list(bar_trace.x) == ["Alimentação", "Transporte", "Lazer"]
        assert list(bar_trace.y) == [23500, 4590, 1999]
        assert list(bar_trace.text) == ["R$ 235,00", "R$ 45,90", "R$ 19,99"]
        assert "Março/2026" in fig.layout.title.text
        assert "R$ 300,89" in fig.layout.title.text

        # Garante que a figura é serializável para JSON (pronta para API web futura)
        serialized = json.loads(fig.to_json())
        assert "data" in serialized and "layout" in serialized

    def test_donut_chart_contains_exact_integer_cents_and_total_annotation(
        self,
    ) -> None:
        summary_df = _sample_category_summary()

        fig = create_monthly_category_donut_chart(summary_df, year=2026, month=3)

        assert isinstance(fig, go.Figure)
        assert len(fig.data) == 1
        pie_trace = fig.data[0]
        assert isinstance(pie_trace, go.Pie)
        assert pie_trace.hole == 0.45
        assert list(pie_trace.labels) == ["Alimentação", "Transporte", "Lazer"]
        assert list(pie_trace.values) == [23500, 4590, 1999]
        assert "Março/2026" in fig.layout.title.text
        assert any("R$ 300,89" in ann.text for ann in fig.layout.annotations)

    def test_empty_summary_renders_clean_empty_state_charts(self) -> None:
        empty_summary = _empty_category_summary()

        bar_fig = create_monthly_category_bar_chart(empty_summary, 2026, 3)
        donut_fig = create_monthly_category_donut_chart(empty_summary, 2026, 3)

        for fig in (bar_fig, donut_fig):
            assert isinstance(fig, go.Figure)
            assert len(fig.data) == 0
            assert "Março/2026" in fig.layout.title.text
            assert any(
                "Nenhum gasto líquido" in ann.text for ann in fig.layout.annotations
            )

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
        bar_fig = create_monthly_category_bar_chart(summary_df, year=2026, month=3)
        donut_fig = create_monthly_category_donut_chart(summary_df, year=2026, month=3)

        assert summary_df["category"].tolist() == ["Alimentação", "Lazer", "Transporte"]
        assert summary_df["net_expense_in_cents"].tolist() == [20000, 3990, 2850]
        assert list(bar_fig.data[0].y) == [20000, 3990, 2850]
        assert list(donut_fig.data[0].values) == [20000, 3990, 2850]
        assert "R$ 268,40" in bar_fig.layout.title.text
