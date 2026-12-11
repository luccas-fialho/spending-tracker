"""Construção de gráficos mensais interativos em Plotly a partir de DataFrames."""

from numbers import Integral

import pandas as pd
import plotly.graph_objects as go

from src.analytics.monthly import (
    DAILY_CUMULATIVE_COLUMNS,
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

# Cores validadas (contraste >= 3:1 e separação para daltonismo): o mês
# selecionado em destaque e o mês anterior em cinza de contexto.
PACE_CURRENT_COLOR = "#1A5FB4"
PACE_PREVIOUS_COLOR = "#878F8A"
_INK_SECONDARY = "#56645C"
_GRIDLINE = "#E3E8E4"
_FONT_FAMILY = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'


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


def _validate_daily_cumulative_dataframe(daily_df: pd.DataFrame) -> None:
    """Valida o contrato da série diária acumulada (colunas e inteiros)."""
    missing = [col for col in DAILY_CUMULATIVE_COLUMNS if col not in daily_df.columns]
    if missing:
        raise ValueError(
            f"Colunas obrigatórias da série diária ausentes: {', '.join(missing)}"
        )
    for column in DAILY_CUMULATIVE_COLUMNS:
        if daily_df.empty:
            continue
        if not pd.api.types.is_integer_dtype(
            daily_df[column]
        ) or pd.api.types.is_bool_dtype(daily_df[column]):
            raise TypeError(f"A coluna '{column}' deve conter inteiros.")


def _pace_trace(
    daily_df: pd.DataFrame,
    name: str,
    color: str,
    width: float,
) -> go.Scatter:
    """Cria a linha em degraus de uma série acumulada com dica em R$."""
    days = [int(day) for day in daily_df["day"]]
    cents = [int(value) for value in daily_df["cumulative_net_expense_in_cents"]]
    return go.Scatter(
        x=days,
        y=cents,
        name=name,
        mode="lines",
        line={"color": color, "width": width, "shape": "hv"},
        customdata=[format_cents_as_brl(value) for value in cents],
        hovertemplate=f"{name}, dia %{{x}}: %{{customdata}}<extra></extra>",
    )


def create_monthly_pace_chart(
    current_df: pd.DataFrame,
    year: int,
    month: int,
    previous_df: pd.DataFrame | None = None,
) -> go.Figure:
    """Gera a linha do gasto acumulado no mês, comparada ao mês anterior.

    O mês selecionado aparece em destaque e o anterior em cinza, para mostrar
    se o ritmo de gastos está acima ou abaixo do mês passado no mesmo dia.
    """
    validate_year_month(year, month)
    _validate_daily_cumulative_dataframe(current_df)
    if previous_df is not None:
        _validate_daily_cumulative_dataframe(previous_df)

    current_name = PT_BR_MONTH_NAMES[month]
    previous_month = 12 if month == 1 else month - 1
    previous_name = PT_BR_MONTH_NAMES[previous_month]

    traces: list[go.Scatter] = []
    max_cents = 0
    if previous_df is not None and not previous_df.empty:
        traces.append(_pace_trace(previous_df, previous_name, PACE_PREVIOUS_COLOR, 2))
        max_cents = max(max_cents, int(previous_df.iloc[:, 1].max()))
    if not current_df.empty:
        traces.append(_pace_trace(current_df, current_name, PACE_CURRENT_COLOR, 2.5))
        max_cents = max(max_cents, int(current_df.iloc[:, 1].max()))

    fig = go.Figure(data=traces)
    axis_font = {"family": _FONT_FAMILY, "size": 11, "color": _INK_SECONDARY}
    fig.update_layout(
        template="none",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=axis_font,
        margin={"t": 8, "b": 28, "l": 4, "r": 4},
        showlegend=False,
        hovermode="closest",
        dragmode=False,
        hoverlabel={
            "bgcolor": "#FFFFFF",
            "bordercolor": _GRIDLINE,
            "font": {"family": _FONT_FAMILY, "size": 13, "color": "#1B2620"},
        },
    )
    fig.update_xaxes(
        range=[0.5, 31.5],
        tickvals=[1, 8, 15, 22, 29],
        ticktext=["1", "8", "15", "22", "29"],
        showgrid=False,
        zeroline=False,
        showline=True,
        linecolor="#C7CFC9",
        fixedrange=True,
    )

    if not traces:
        fig.update_yaxes(visible=False, fixedrange=True)
        fig.add_annotation(
            text="Nenhum gasto neste mês.",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font={"size": 14, "color": _INK_SECONDARY},
        )
        return fig

    # Escala justa ao maior valor, com folga para o rótulo da marca mais alta.
    range_top = max(1, max_cents * 112 // 100)
    tick_vals, _ = _compute_brl_axis_ticks(max_cents, target_steps=3)
    visible_ticks = [value for value in tick_vals[1:] if value <= max_cents]
    # Marcas redondas dispensam os centavos ("R$ 2.000" em vez de "R$ 2.000,00").
    tick_texts = [
        format_cents_as_brl(value).removesuffix(",00") for value in visible_ticks
    ]
    fig.update_yaxes(
        tickmode="array",
        tickvals=visible_ticks,
        ticktext=tick_texts,
        ticklabelposition="inside top",
        range=[0, range_top],
        showgrid=True,
        gridcolor=_GRIDLINE,
        zeroline=False,
        fixedrange=True,
    )
    return fig
