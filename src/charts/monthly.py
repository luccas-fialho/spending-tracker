"""Construção de gráficos mensais interativos em Plotly a partir de DataFrames."""

from numbers import Integral

import pandas as pd
import plotly.graph_objects as go

from src.analytics.monthly import (
    validate_category_summary_dataframe,
    validate_year_month,
)

PT_BR_MONTH_NAMES: dict[int, str] = {
    1: "Janeiro",
    2: "Fevereiro",
    3: "Março",
    4: "Abril",
    5: "Maio",
    6: "Junho",
    7: "Julho",
    8: "Agosto",
    9: "Setembro",
    10: "Outubro",
    11: "Novembro",
    12: "Dezembro",
}

_CHART_PALETTE: tuple[str, ...] = (
    "#6C2BD9",
    "#2563EB",
    "#0D9488",
    "#D97706",
    "#E11D48",
    "#4F46E5",
    "#059669",
    "#9333EA",
    "#EA580C",
    "#475569",
)


def format_cents_as_brl(value_in_cents: int) -> str:
    """Formata um valor inteiro em centavos como moeda brasileira (ex.: ``R$ 1.234,56``)."""
    if isinstance(value_in_cents, bool) or not isinstance(value_in_cents, Integral):
        raise TypeError(
            "O valor para formatação BRL deve ser inteiro em centavos, nunca float ou bool."
        )

    exact_cents = int(value_in_cents)
    reais, centavos = divmod(abs(exact_cents), 100)
    reais_formatted = f"{reais:,}".replace(",", ".")
    prefix = "-R$ " if exact_cents < 0 else "R$ "
    return f"{prefix}{reais_formatted},{centavos:02d}"


def format_month_reference(year: int, month: int) -> str:
    """Formata o mês de referência em português (ex.: ``Março/2026``)."""
    validate_year_month(year, month)
    return f"{PT_BR_MONTH_NAMES[month]}/{year}"


def _compute_brl_axis_ticks(
    max_cents: int,
    target_steps: int = 5,
) -> tuple[list[int], list[str]]:
    """Calcula marcas redondas em centavos inteiros e seus rótulos em R$."""
    if max_cents <= 0:
        return [0], [format_cents_as_brl(0)]

    raw_step = max(1, (max_cents + target_steps - 1) // target_steps)
    magnitude = 10 ** max(0, len(str(raw_step)) - 1)
    step = magnitude
    for multiplier in (1, 2, 5, 10):
        candidate = multiplier * magnitude
        if candidate >= raw_step:
            step = candidate
            break

    top_tick = ((max_cents + step - 1) // step) * step
    tick_vals = list(range(0, top_tick + 1, step))
    tick_texts = [format_cents_as_brl(value) for value in tick_vals]
    return tick_vals, tick_texts


def _build_empty_monthly_figure(title: str) -> go.Figure:
    """Cria uma figura Plotly limpa informando ausência de gastos no mês."""
    fig = go.Figure()
    fig.update_layout(
        title={"text": title, "x": 0.5, "xanchor": "center"},
        template="plotly_white",
        xaxis={"visible": False},
        yaxis={"visible": False},
        annotations=[
            {
                "text": "Nenhum gasto líquido registrado neste mês.",
                "xref": "paper",
                "yref": "paper",
                "x": 0.5,
                "y": 0.5,
                "showarrow": False,
                "font": {"size": 15, "color": "#64748B"},
            }
        ],
    )
    return fig


def create_monthly_category_bar_chart(
    summary_df: pd.DataFrame,
    year: int,
    month: int,
) -> go.Figure:
    """Gera gráfico interativo de barras com os gastos líquidos por categoria do mês."""
    validate_category_summary_dataframe(summary_df)
    month_ref = format_month_reference(year, month)

    if summary_df.empty:
        return _build_empty_monthly_figure(
            f"Gastos por Categoria — {month_ref} (Total: {format_cents_as_brl(0)})"
        )

    categories = [str(cat) for cat in summary_df["category"]]
    cents_values = [int(cents) for cents in summary_df["net_expense_in_cents"]]
    counts = [int(count) for count in summary_df["transaction_count"]]
    brl_labels = [format_cents_as_brl(cents) for cents in cents_values]
    total_brl = format_cents_as_brl(sum(cents_values))

    tick_vals, tick_texts = _compute_brl_axis_ticks(max(cents_values))
    bar_colors = [
        _CHART_PALETTE[idx % len(_CHART_PALETTE)] for idx in range(len(categories))
    ]
    custom_data = list(zip(brl_labels, counts))

    fig = go.Figure(
        data=[
            go.Bar(
                x=categories,
                y=cents_values,
                text=brl_labels,
                textposition="outside",
                cliponaxis=False,
                marker={"color": bar_colors},
                customdata=custom_data,
                hovertemplate=(
                    "<b>%{x}</b><br>"
                    "Gasto líquido: %{customdata[0]}<br>"
                    "Transações: %{customdata[1]}"
                    "<extra></extra>"
                ),
            )
        ]
    )

    fig.update_layout(
        title={
            "text": f"Gastos por Categoria — {month_ref} (Total: {total_brl})",
            "x": 0.5,
            "xanchor": "center",
        },
        template="plotly_white",
        xaxis={"title": "Categoria"},
        yaxis={
            "title": "Gasto líquido (R$)",
            "tickmode": "array",
            "tickvals": tick_vals,
            "ticktext": tick_texts,
            "range": [0, tick_vals[-1] * 115 // 100],
        },
        margin={"t": 70, "b": 60, "l": 80, "r": 40},
    )
    return fig


def create_monthly_category_donut_chart(
    summary_df: pd.DataFrame,
    year: int,
    month: int,
) -> go.Figure:
    """Gera gráfico interativo de rosca com a distribuição percentual dos gastos do mês."""
    validate_category_summary_dataframe(summary_df)
    month_ref = format_month_reference(year, month)

    if summary_df.empty:
        return _build_empty_monthly_figure(
            f"Distribuição de Gastos — {month_ref} (Total: {format_cents_as_brl(0)})"
        )

    categories = [str(cat) for cat in summary_df["category"]]
    cents_values = [int(cents) for cents in summary_df["net_expense_in_cents"]]
    counts = [int(count) for count in summary_df["transaction_count"]]
    brl_labels = [format_cents_as_brl(cents) for cents in cents_values]
    total_brl = format_cents_as_brl(sum(cents_values))

    slice_colors = [
        _CHART_PALETTE[idx % len(_CHART_PALETTE)] for idx in range(len(categories))
    ]
    custom_data = list(zip(brl_labels, counts))

    fig = go.Figure(
        data=[
            go.Pie(
                labels=categories,
                values=cents_values,
                hole=0.45,
                sort=False,
                marker={"colors": slice_colors},
                textinfo="label+percent",
                customdata=custom_data,
                hovertemplate=(
                    "<b>%{label}</b><br>"
                    "Gasto líquido: %{customdata[0]}<br>"
                    "Participação: %{percent}<br>"
                    "Transações: %{customdata[1]}"
                    "<extra></extra>"
                ),
            )
        ]
    )

    fig.update_layout(
        title={
            "text": f"Distribuição de Gastos — {month_ref}",
            "x": 0.5,
            "xanchor": "center",
        },
        template="plotly_white",
        annotations=[
            {
                "text": f"Total<br><b>{total_brl}</b>",
                "x": 0.5,
                "y": 0.5,
                "font": {"size": 14},
                "showarrow": False,
            }
        ],
        margin={"t": 70, "b": 50, "l": 40, "r": 40},
    )
    return fig
