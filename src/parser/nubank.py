"""Importação, validação e normalização de extratos bancários em CSV do Nubank."""

from collections.abc import Iterable, Sequence
from decimal import Decimal, InvalidOperation
import io
import math
from pathlib import Path

import pandas as pd

from src.schema import (
    STANDARD_COLUMNS,
    create_empty_transactions_dataframe,
    validate_transactions_dataframe,
)

REQUIRED_NUBANK_COLUMNS: tuple[str, ...] = (
    "Data",
    "Valor",
    "Identificador",
    "Descrição",
)

CANDIDATE_ENCODINGS: tuple[str, ...] = ("utf-8-sig", "cp1252", "latin-1")


def parse_value_to_cents(raw_value: str | int | Decimal) -> int:
    """Converte um valor monetário com ponto decimal para centavos inteiros.

    Nunca utiliza ``float`` na conversão para preservar exatidão monetária.
    Valores negativos representam gastos e positivos representam receitas.
    """
    if isinstance(raw_value, bool):
        raise TypeError(
            "Valores monetários não devem usar bool; informe string, int ou Decimal."
        )
    if isinstance(raw_value, float):
        if math.isnan(raw_value):
            raise ValueError("Valor monetário ausente.")
        raise TypeError(
            "Valores monetários não devem usar float; informe string, int ou Decimal."
        )
    if raw_value is None or pd.isna(raw_value):
        raise ValueError("Valor monetário ausente.")

    if isinstance(raw_value, str):
        cleaned = raw_value.strip()
        if not cleaned:
            raise ValueError("Valor monetário vazio.")
        if "," in cleaned:
            raise ValueError(
                f"Valor monetário inválido ({raw_value!r}): esperado ponto decimal."
            )
        try:
            decimal_value = Decimal(cleaned)
        except InvalidOperation as exc:
            raise ValueError(f"Valor monetário inválido ({raw_value!r}).") from exc
    elif isinstance(raw_value, int):
        decimal_value = Decimal(raw_value)
    elif isinstance(raw_value, Decimal):
        decimal_value = raw_value
    else:
        raise ValueError(f"Valor monetário inválido ({raw_value!r}).")

    if not decimal_value.is_finite():
        raise ValueError(f"Valor monetário não finito ({raw_value!r}).")

    cents_decimal = decimal_value * 100
    if cents_decimal != cents_decimal.to_integral_value():
        raise ValueError(
            f"Valor monetário com mais de duas casas decimais ({raw_value!r})."
        )

    return int(cents_decimal)


def parse_nubank_dataframe(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza um DataFrame bruto do extrato Nubank para o modelo interno.

    Função pura (sem I/O): valida colunas e tipos, converte datas para ``datetime``
    e valores para centavos inteiros, inicializa ``category`` vazia e deduplica
    transações pelo ``identifier``.
    """
    missing_columns = [
        column for column in REQUIRED_NUBANK_COLUMNS if column not in raw_df.columns
    ]
    if missing_columns:
        missing_list = ", ".join(missing_columns)
        raise ValueError(
            f"Colunas obrigatórias ausentes no extrato Nubank: {missing_list}"
        )

    if raw_df.empty:
        return create_empty_transactions_dataframe()

    if raw_df["Identificador"].isna().any():
        raise ValueError("Identificador ausente em uma ou mais transações.")
    identifiers = raw_df["Identificador"].astype("str").str.strip()
    if (identifiers == "").any():
        raise ValueError("Identificador vazio em uma ou mais transações.")

    if raw_df["Descrição"].isna().any():
        raise ValueError("Descrição ausente em uma ou mais transações.")
    descriptions = raw_df["Descrição"].astype("str").str.strip()

    if raw_df["Data"].isna().any():
        raise ValueError("Data inválida ou ausente no extrato.")
    raw_dates = raw_df["Data"].astype("str").str.strip()
    if (raw_dates == "").any():
        raise ValueError("Data inválida no extrato: valor vazio.")

    try:
        transaction_dates = pd.to_datetime(
            raw_dates,
            format="%d/%m/%Y",
            errors="raise",
        )
    except (ValueError, TypeError) as exc:
        raise ValueError(
            "Data inválida no extrato: esperado o formato DD/MM/YYYY."
        ) from exc

    if transaction_dates.isna().any():
        raise ValueError("Data inválida no extrato: esperado o formato DD/MM/YYYY.")

    values_in_cents = pd.Series(
        [parse_value_to_cents(value) for value in raw_df["Valor"]],
        index=raw_df.index,
        dtype="int64",
    )

    normalized = pd.DataFrame(
        {
            "identifier": identifiers,
            "transaction_date": transaction_dates,
            "value_in_cents": values_in_cents,
            "description": descriptions,
            "category": pd.Series("", index=raw_df.index, dtype="str"),
        }
    )

    return normalized.drop_duplicates(
        subset=["identifier"],
        keep="first",
    ).reset_index(drop=True)


def combine_transactions(dataframes: Iterable[pd.DataFrame]) -> pd.DataFrame:
    """Consolida múltiplos DataFrames padronizados deduplicando por ``identifier``."""
    frames: list[pd.DataFrame] = []
    for df in dataframes:
        validate_transactions_dataframe(df)
        frames.append(df.loc[:, list(STANDARD_COLUMNS)])

    if not frames:
        return create_empty_transactions_dataframe()

    combined = pd.concat(frames, ignore_index=True)
    if combined.empty:
        return create_empty_transactions_dataframe()

    return combined.drop_duplicates(
        subset=["identifier"],
        keep="first",
    ).reset_index(drop=True)


def read_raw_nubank_csv_bytes(
    content: bytes,
    *,
    source_name: str = "<upload>",
    encoding: str | None = None,
) -> pd.DataFrame:
    """Decodifica e lê o conteúdo bruto em bytes de um CSV do Nubank como texto."""
    if not content or not content.strip():
        raise ValueError(f"O arquivo CSV está vazio: {source_name}")

    encodings_to_try = (encoding,) if encoding is not None else CANDIDATE_ENCODINGS
    last_decode_error: UnicodeDecodeError | None = None

    for candidate_encoding in encodings_to_try:
        try:
            decoded_text = content.decode(candidate_encoding)
            return pd.read_csv(
                io.StringIO(decoded_text),
                sep=",",
                dtype="str",
                keep_default_na=False,
            )
        except UnicodeDecodeError as exc:
            last_decode_error = exc
        except pd.errors.EmptyDataError as exc:
            raise ValueError(f"O arquivo CSV está vazio: {source_name}") from exc

    raise ValueError(
        f"Não foi possível decodificar o arquivo CSV: {source_name}"
    ) from last_decode_error


def read_raw_nubank_csv(
    file_path: str | Path,
    encoding: str | None = None,
) -> pd.DataFrame:
    """Lê um arquivo CSV do Nubank mantendo todos os campos brutos como texto."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo CSV não encontrado: {path}")

    return read_raw_nubank_csv_bytes(
        path.read_bytes(),
        source_name=str(path),
        encoding=encoding,
    )


def load_nubank_csv(
    file_paths: str | Path | Sequence[str | Path],
    encoding: str | None = None,
) -> pd.DataFrame:
    """Carrega, normaliza e deduplica um ou mais arquivos CSV de extrato do Nubank."""
    if isinstance(file_paths, (str, Path)):
        paths = [Path(file_paths)]
    else:
        paths = [Path(path) for path in file_paths]

    if not paths:
        raise ValueError("Informe ao menos um arquivo CSV para importação.")

    parsed_frames = [
        parse_nubank_dataframe(read_raw_nubank_csv(path, encoding=encoding))
        for path in paths
    ]
    return combine_transactions(parsed_frames)
