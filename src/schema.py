"""Definição e validação do modelo interno padronizado de transações (DataFrame)."""

import pandas as pd

STANDARD_COLUMNS: tuple[str, ...] = (
    "identifier",
    "transaction_date",
    "value_in_cents",
    "description",
    "category",
)


def create_empty_transactions_dataframe() -> pd.DataFrame:
    """Cria um DataFrame vazio seguindo o schema e os tipos do modelo interno."""
    return pd.DataFrame(
        {
            "identifier": pd.Series(dtype="str"),
            "transaction_date": pd.Series(dtype="datetime64[us]"),
            "value_in_cents": pd.Series(dtype="int64"),
            "description": pd.Series(dtype="str"),
            "category": pd.Series(dtype="str"),
        }
    )


def validate_transactions_dataframe(df: pd.DataFrame) -> None:
    """Valida se o DataFrame respeita as colunas, tipos e restrições do modelo interno."""
    missing_columns = [
        column for column in STANDARD_COLUMNS if column not in df.columns
    ]
    if missing_columns:
        missing_list = ", ".join(missing_columns)
        raise ValueError(f"Colunas do modelo interno ausentes: {missing_list}")

    if df.empty:
        return

    if (
        not pd.api.types.is_integer_dtype(df["value_in_cents"])
        or pd.api.types.is_bool_dtype(df["value_in_cents"])
    ):
        raise TypeError(
            "A coluna 'value_in_cents' deve conter inteiros (centavos), nunca float ou bool."
        )

    if not pd.api.types.is_datetime64_any_dtype(df["transaction_date"]):
        raise TypeError("A coluna 'transaction_date' deve ser do tipo datetime.")

    for column in STANDARD_COLUMNS:
        if df[column].isna().any():
            raise ValueError(
                f"A coluna '{column}' contém valores nulos não permitidos."
            )

    identifiers = df["identifier"].astype("str").str.strip()
    if (identifiers == "").any():
        raise ValueError("A coluna 'identifier' contém valores vazios.")
