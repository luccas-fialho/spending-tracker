"""Filtragem e agregação mensal de transações em pandas usando centavos inteiros."""

import pandas as pd

from src.categorizer.rules import FALLBACK_CATEGORY
from src.schema import (
    STANDARD_COLUMNS,
    create_empty_transactions_dataframe,
    validate_transactions_dataframe,
)

AVAILABLE_MONTHS_COLUMNS: tuple[str, ...] = ("year", "month", "month_label")

CATEGORY_SUMMARY_COLUMNS: tuple[str, ...] = (
    "category",
    "net_expense_in_cents",
    "transaction_count",
)


def create_empty_available_months_dataframe() -> pd.DataFrame:
    """Cria um DataFrame vazio para a listagem de meses disponíveis."""
    return pd.DataFrame(
        {
            "year": pd.Series(dtype="int64"),
            "month": pd.Series(dtype="int64"),
            "month_label": pd.Series(dtype="str"),
        }
    )


def create_empty_category_summary_dataframe() -> pd.DataFrame:
    """Cria um DataFrame vazio para o resumo mensal de gastos por categoria."""
    return pd.DataFrame(
        {
            "category": pd.Series(dtype="str"),
            "net_expense_in_cents": pd.Series(dtype="int64"),
            "transaction_count": pd.Series(dtype="int64"),
        }
    )


def validate_year_month(year: int, month: int) -> None:
    """Valida se ano e mês são inteiros dentro do intervalo calendário válido."""
    if isinstance(year, bool) or not isinstance(year, int):
        raise TypeError("O ano deve ser um número inteiro.")
    if isinstance(month, bool) or not isinstance(month, int):
        raise TypeError("O mês deve ser um número inteiro.")

    if not (1900 <= year <= 9999):
        raise ValueError("O ano deve estar entre 1900 e 9999.")
    if not (1 <= month <= 12):
        raise ValueError("O mês deve estar entre 1 e 12.")


def validate_category_summary_dataframe(summary_df: pd.DataFrame) -> None:
    """Valida o contrato do DataFrame agregado de gastos líquidos por categoria."""
    missing_columns = [
        column
        for column in CATEGORY_SUMMARY_COLUMNS
        if column not in summary_df.columns
    ]
    if missing_columns:
        missing_list = ", ".join(missing_columns)
        raise ValueError(
            f"Colunas obrigatórias do resumo por categoria ausentes: {missing_list}"
        )

    if summary_df.empty:
        return

    for int_column in ("net_expense_in_cents", "transaction_count"):
        if (
            not pd.api.types.is_integer_dtype(summary_df[int_column])
            or pd.api.types.is_bool_dtype(summary_df[int_column])
        ):
            raise TypeError(
                f"A coluna '{int_column}' deve conter inteiros, nunca float ou bool."
            )

    for column in CATEGORY_SUMMARY_COLUMNS:
        if summary_df[column].isna().any():
            raise ValueError(
                f"A coluna '{column}' contém valores nulos não permitidos."
            )

    if (
        (summary_df["net_expense_in_cents"] <= 0).any()
        or (summary_df["transaction_count"] <= 0).any()
    ):
        raise ValueError(
            "Os valores de gasto líquido e contagem devem ser inteiros positivos."
        )

    categories = summary_df["category"].astype("str").str.strip()
    if (categories == "").any():
        raise ValueError("A coluna 'category' contém nomes vazios.")


def extract_available_months(df: pd.DataFrame) -> pd.DataFrame:
    """Extrai os meses distintos presentes nas transações em ordem cronológica."""
    validate_transactions_dataframe(df)
    if df.empty:
        return create_empty_available_months_dataframe()

    months_df = (
        pd.DataFrame(
            {
                "year": df["transaction_date"].dt.year.astype("int64"),
                "month": df["transaction_date"].dt.month.astype("int64"),
            }
        )
        .drop_duplicates()
        .sort_values(by=["year", "month"], ascending=[True, True])
        .reset_index(drop=True)
    )

    months_df["month_label"] = pd.Series(
        [
            f"{int(year):04d}-{int(month):02d}"
            for year, month in zip(months_df["year"], months_df["month"])
        ],
        index=months_df.index,
        dtype="str",
    )
    return months_df.loc[:, list(AVAILABLE_MONTHS_COLUMNS)]


def filter_transactions_by_month(
    df: pd.DataFrame,
    year: int,
    month: int,
) -> pd.DataFrame:
    """Filtra transações pertencentes ao ano e mês selecionados sem mutar a entrada."""
    validate_transactions_dataframe(df)
    validate_year_month(year, month)

    if df.empty:
        return create_empty_transactions_dataframe()

    mask = (df["transaction_date"].dt.year == year) & (
        df["transaction_date"].dt.month == month
    )
    filtered = df.loc[mask, list(STANDARD_COLUMNS)].copy().reset_index(drop=True)
    if filtered.empty:
        return create_empty_transactions_dataframe()

    return filtered


def aggregate_monthly_expenses_by_category(
    df: pd.DataFrame,
    year: int,
    month: int,
) -> pd.DataFrame:
    """Agrega o gasto líquido por categoria dentro de um mês em centavos inteiros.

    Soma ``value_in_cents`` por categoria preservando a visão de gasto líquido
    (estornos/reembolsos na mesma categoria abatem o gasto do mês). Apenas categorias
    com saldo líquido negativo (gasto líquido > 0) entram no resultado, ordenadas
    do maior para o menor gasto.
    """
    month_df = filter_transactions_by_month(df, year=year, month=month)
    if month_df.empty:
        return create_empty_category_summary_dataframe()

    normalized_categories = (
        month_df["category"]
        .astype("str")
        .str.strip()
        .replace("", FALLBACK_CATEGORY)
    )

    working = pd.DataFrame(
        {
            "category": normalized_categories,
            "value_in_cents": month_df["value_in_cents"].astype("int64"),
        }
    )

    grouped = working.groupby("category", as_index=False, sort=False).agg(
        net_balance_in_cents=("value_in_cents", "sum"),
        transaction_count=("value_in_cents", "count"),
    )

    net_expenses = grouped.loc[grouped["net_balance_in_cents"] < 0].copy()
    if net_expenses.empty:
        return create_empty_category_summary_dataframe()

    net_expenses["net_expense_in_cents"] = (
        -net_expenses["net_balance_in_cents"]
    ).astype("int64")
    net_expenses["transaction_count"] = net_expenses["transaction_count"].astype(
        "int64"
    )
    net_expenses["category"] = net_expenses["category"].astype("str")

    sorted_summary = (
        net_expenses.sort_values(
            by=["net_expense_in_cents", "category"],
            ascending=[False, True],
        )
        .loc[:, list(CATEGORY_SUMMARY_COLUMNS)]
        .reset_index(drop=True)
    )
    return sorted_summary


DAILY_CUMULATIVE_COLUMNS: tuple[str, ...] = (
    "day",
    "cumulative_net_expense_in_cents",
)


def create_empty_daily_cumulative_dataframe() -> pd.DataFrame:
    """Cria um DataFrame vazio para a evolução diária acumulada de gastos."""
    return pd.DataFrame(
        {
            "day": pd.Series(dtype="int64"),
            "cumulative_net_expense_in_cents": pd.Series(dtype="int64"),
        }
    )


def compute_daily_cumulative_expense(
    df: pd.DataFrame,
    year: int,
    month: int,
) -> pd.DataFrame:
    """Calcula o gasto líquido acumulado dia a dia dentro do mês.

    Considera apenas as categorias que entram no resumo mensal (gasto líquido
    positivo), de modo que o último ponto coincide com o total do mês. A série
    vai do dia 1 até o último dia com transação, preenchendo dias sem movimento.
    """
    summary = aggregate_monthly_expenses_by_category(df, year=year, month=month)
    if summary.empty:
        return create_empty_daily_cumulative_dataframe()

    month_df = filter_transactions_by_month(df, year=year, month=month)
    categories = (
        month_df["category"].astype("str").str.strip().replace("", FALLBACK_CATEGORY)
    )
    included = month_df.loc[categories.isin(set(summary["category"]))]

    daily_net = (
        included.groupby(included["transaction_date"].dt.day)["value_in_cents"]
        .sum()
        .astype("int64")
    )
    last_day = int(month_df["transaction_date"].dt.day.max())
    all_days = pd.RangeIndex(1, last_day + 1)
    filled = daily_net.reindex(all_days, fill_value=0).astype("int64")

    return pd.DataFrame(
        {
            "day": pd.Series(all_days, dtype="int64"),
            "cumulative_net_expense_in_cents": pd.Series(
                (-filled.cumsum()).to_numpy(), dtype="int64"
            ),
        }
    )


def compute_monthly_cash_flow(
    df: pd.DataFrame,
    year: int,
    month: int,
) -> tuple[int, int]:
    """Retorna ``(entradas, saídas)`` brutas do mês em centavos (saídas positivas)."""
    month_df = filter_transactions_by_month(df, year=year, month=month)
    if month_df.empty:
        return 0, 0
    values = month_df["value_in_cents"].astype("int64")
    inflow = int(values[values > 0].sum())
    outflow = int(-values[values < 0].sum())
    return inflow, outflow


def previous_year_month(year: int, month: int) -> tuple[int, int]:
    """Retorna o ano e o mês imediatamente anteriores ao informado."""
    validate_year_month(year, month)
    if month == 1:
        return year - 1, 12
    return year, month - 1
