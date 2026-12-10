"""Testes unitários para importação e normalização de extratos CSV do Nubank."""

from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from src.parser.nubank import (
    STANDARD_COLUMNS,
    combine_transactions,
    load_nubank_csv,
    parse_nubank_dataframe,
    parse_value_to_cents,
    read_raw_nubank_csv,
)


class TestParseValueToCents:
    """Testes para conversão exata de valores monetários em centavos inteiros."""

    @pytest.mark.parametrize(
        ("raw_value", "expected_cents"),
        [
            ("-45.90", -4590),
            ("3500.00", 350000),
            ("0.00", 0),
            ("-0.00", 0),
            ("-0.01", -1),
            ("100", 10000),
            ("12.5", 1250),
            ("+25.75", 2575),
            ("  -19.90  ", -1990),
            # Valores que sofrem erro de precisão binária se convertidos via float
            ("0.29", 29),
            ("-0.57", -57),
            ("-19.99", -1999),
            ("114.90", 11490),
            (Decimal("-89.95"), -8995),
            (42, 4200),
        ],
    )
    def test_converts_valid_values_to_exact_integer_cents(
        self, raw_value: str | int | Decimal, expected_cents: int
    ) -> None:
        result = parse_value_to_cents(raw_value)
        assert result == expected_cents
        assert type(result) is int

    @pytest.mark.parametrize("invalid_type_value", [19.90, -0.29, True, False])
    def test_rejects_float_and_bool_inputs(self, invalid_type_value: object) -> None:
        with pytest.raises(TypeError):
            parse_value_to_cents(invalid_type_value)  # type: ignore[arg-type]

    @pytest.mark.parametrize(
        "invalid_value",
        [
            "",
            "   ",
            None,
            "10,50",
            "10.123",
            "-0.005",
            "abc",
            "NaN",
            "Infinity",
            "-Infinity",
        ],
    )
    def test_rejects_malformed_monetary_strings(self, invalid_value: object) -> None:
        with pytest.raises(ValueError):
            parse_value_to_cents(invalid_value)  # type: ignore[arg-type]


class TestParseNubankDataframe:
    """Testes para a transformação pura do DataFrame bruto do Nubank."""

    def test_normalizes_valid_dataframe_to_standard_schema(self) -> None:
        raw_df = pd.DataFrame(
            {
                "Data": ["05/03/2026", "10/03/2026", "15/03/2026"],
                "Valor": ["4500.00", "-38.90", "-0.29"],
                "Identificador": [
                    "id-receita-001",
                    "id-gasto-002",
                    "id-gasto-003",
                ],
                "Descrição": [
                    "Transferência recebida pelo Pix - Empresa Fictícia LTDA",
                    "Compra no débito - Padaria Pão Quente",
                    "Compra no débito - Café Expresso",
                ],
            }
        )

        result = parse_nubank_dataframe(raw_df)

        assert tuple(result.columns) == STANDARD_COLUMNS
        assert len(result) == 3
        assert result["identifier"].tolist() == [
            "id-receita-001",
            "id-gasto-002",
            "id-gasto-003",
        ]
        assert result["transaction_date"].tolist() == [
            pd.Timestamp("2026-03-05"),
            pd.Timestamp("2026-03-10"),
            pd.Timestamp("2026-03-15"),
        ]
        assert result["value_in_cents"].tolist() == [450000, -3890, -29]
        assert result["category"].tolist() == ["", "", ""]

        # Garante os tipos padronizados esperados pelas próximas camadas
        assert pd.api.types.is_string_dtype(result["identifier"])
        assert pd.api.types.is_datetime64_any_dtype(result["transaction_date"])
        assert pd.api.types.is_integer_dtype(result["value_in_cents"])
        assert pd.api.types.is_string_dtype(result["description"])
        assert pd.api.types.is_string_dtype(result["category"])

        # Permite derivar mês de referência diretamente da coluna de data
        assert result["transaction_date"].dt.month.tolist() == [3, 3, 3]
        assert result["transaction_date"].dt.year.tolist() == [2026, 2026, 2026]

    def test_does_not_mutate_input_dataframe(self) -> None:
        raw_df = pd.DataFrame(
            {
                "Data": ["01/04/2026"],
                "Valor": ["-25.00"],
                "Identificador": ["id-001"],
                "Descrição": ["Supermercado Fictício"],
            }
        )
        original_copy = raw_df.copy(deep=True)

        _ = parse_nubank_dataframe(raw_df)

        pd.testing.assert_frame_equal(raw_df, original_copy)

    def test_empty_dataframe_returns_empty_standardized_schema(self) -> None:
        raw_df = pd.DataFrame(columns=["Data", "Valor", "Identificador", "Descrição"])

        result = parse_nubank_dataframe(raw_df)

        assert result.empty
        assert tuple(result.columns) == STANDARD_COLUMNS
        assert pd.api.types.is_string_dtype(result["identifier"])
        assert pd.api.types.is_datetime64_any_dtype(result["transaction_date"])
        assert pd.api.types.is_integer_dtype(result["value_in_cents"])
        assert pd.api.types.is_string_dtype(result["description"])
        assert pd.api.types.is_string_dtype(result["category"])

    def test_deduplicates_by_identifier_keeping_first_occurrence(self) -> None:
        raw_df = pd.DataFrame(
            {
                "Data": ["10/03/2026", "10/03/2026", "11/03/2026"],
                "Valor": ["-50.00", "-50.00", "-15.00"],
                "Identificador": ["id-duplicado", "id-duplicado", "id-unico"],
                "Descrição": ["Farmácia Central", "Farmácia Central", "Transporte App"],
            }
        )

        result = parse_nubank_dataframe(raw_df)

        assert len(result) == 2
        assert result["identifier"].tolist() == ["id-duplicado", "id-unico"]
        assert result.index.tolist() == [0, 1]

    def test_strips_surrounding_whitespace_from_fields(self) -> None:
        raw_df = pd.DataFrame(
            {
                "Data": [" 07/03/2026 "],
                "Valor": [" -12.40 "],
                "Identificador": ["  abc-123  "],
                "Descrição": ["  Lanchonete da Esquina  "],
            }
        )

        result = parse_nubank_dataframe(raw_df)

        assert result.loc[0, "identifier"] == "abc-123"
        assert result.loc[0, "description"] == "Lanchonete da Esquina"
        assert result.loc[0, "value_in_cents"] == -1240
        assert result.loc[0, "transaction_date"] == pd.Timestamp("2026-03-07")

    def test_raises_when_required_columns_are_missing(self) -> None:
        incomplete_df = pd.DataFrame(
            {
                "Data": ["01/03/2026"],
                "Valor": ["-10.00"],
            }
        )

        with pytest.raises(ValueError, match="Colunas obrigatórias ausentes"):
            parse_nubank_dataframe(incomplete_df)

    @pytest.mark.parametrize("invalid_date", ["2026-03-01", "31/02/2026", "", "data"])
    def test_raises_on_invalid_date_format(self, invalid_date: str) -> None:
        raw_df = pd.DataFrame(
            {
                "Data": [invalid_date],
                "Valor": ["-10.00"],
                "Identificador": ["id-001"],
                "Descrição": ["Teste data inválida"],
            }
        )

        with pytest.raises(ValueError, match="Data inválida"):
            parse_nubank_dataframe(raw_df)

    @pytest.mark.parametrize("invalid_id", ["", "   ", None])
    def test_raises_on_empty_or_null_identifier(self, invalid_id: str | None) -> None:
        raw_df = pd.DataFrame(
            {
                "Data": ["01/03/2026"],
                "Valor": ["-10.00"],
                "Identificador": [invalid_id],
                "Descrição": ["Teste identificador inválido"],
            }
        )

        with pytest.raises(ValueError, match="Identificador"):
            parse_nubank_dataframe(raw_df)

    def test_raises_on_null_description(self) -> None:
        raw_df = pd.DataFrame(
            {
                "Data": ["01/03/2026"],
                "Valor": ["-10.00"],
                "Identificador": ["id-001"],
                "Descrição": [None],
            }
        )

        with pytest.raises(ValueError, match="Descrição"):
            parse_nubank_dataframe(raw_df)


class TestCombineTransactions:
    """Testes para consolidação e deduplicação entre múltiplos DataFrames."""

    def test_combines_and_deduplicates_across_dataframes(self) -> None:
        df_first = parse_nubank_dataframe(
            pd.DataFrame(
                {
                    "Data": ["28/02/2026", "01/03/2026"],
                    "Valor": ["-80.00", "-22.50"],
                    "Identificador": ["id-fev-01", "id-mar-01"],
                    "Descrição": ["Mercado Bairro", "Ônibus Urbano"],
                }
            )
        )
        df_second = parse_nubank_dataframe(
            pd.DataFrame(
                {
                    "Data": ["01/03/2026", "02/03/2026"],
                    "Valor": ["-22.50", "1200.00"],
                    "Identificador": ["id-mar-01", "id-mar-02"],
                    "Descrição": ["Ônibus Urbano", "Pix Recebido - Freelance"],
                }
            )
        )

        combined = combine_transactions([df_first, df_second])

        assert len(combined) == 3
        assert combined["identifier"].tolist() == [
            "id-fev-01",
            "id-mar-01",
            "id-mar-02",
        ]
        assert combined["value_in_cents"].tolist() == [-8000, -2250, 120000]
        assert combined.index.tolist() == [0, 1, 2]

    def test_empty_iterable_returns_empty_standardized_dataframe(self) -> None:
        combined = combine_transactions([])

        assert combined.empty
        assert tuple(combined.columns) == STANDARD_COLUMNS

    def test_raises_if_dataframe_lacks_standard_columns(self) -> None:
        invalid_df = pd.DataFrame({"identifier": ["id-1"]})

        with pytest.raises(ValueError, match="Colunas do modelo interno ausentes"):
            combine_transactions([invalid_df])


class TestCsvIoAndLoading:
    """Testes de leitura de arquivos CSV fictícios com múltiplos encodings e arquivos."""

    def test_loads_single_csv_via_path_and_str_preserving_commas_in_quotes(
        self, tmp_path: Path
    ) -> None:
        csv_content = (
            "Data,Valor,Identificador,Descrição\n"
            '12/03/2026,-64.90,uuid-0001,"Restaurante Sabor, Grill e Cia"\n'
            "13/03/2026,250.00,uuid-0002,Reembolso de despesa\n"
        )
        csv_file = tmp_path / "nubank_marco.csv"
        csv_file.write_text(csv_content, encoding="utf-8")

        df_from_path = load_nubank_csv(csv_file)
        df_from_str = load_nubank_csv(str(csv_file))

        pd.testing.assert_frame_equal(df_from_path, df_from_str)
        assert len(df_from_path) == 2
        assert df_from_path.loc[0, "description"] == "Restaurante Sabor, Grill e Cia"
        assert df_from_path.loc[0, "value_in_cents"] == -6490
        assert df_from_path.loc[1, "value_in_cents"] == 25000

    def test_loads_multiple_csvs_and_deduplicates_overlapping_records(
        self, tmp_path: Path
    ) -> None:
        csv_1 = tmp_path / "extrato_parte1.csv"
        csv_2 = tmp_path / "extrato_parte2.csv"

        csv_1.write_text(
            "Data,Valor,Identificador,Descrição\n"
            "01/03/2026,-100.00,id-a,Conta de Energia\n"
            "05/03/2026,-49.90,id-b,Internet Fibra\n",
            encoding="utf-8",
        )
        csv_2.write_text(
            "Data,Valor,Identificador,Descrição\n"
            "05/03/2026,-49.90,id-b,Internet Fibra\n"
            "10/03/2026,-35.00,id-c, Assinatura Streaming \n",
            encoding="utf-8",
        )

        result = load_nubank_csv([csv_1, csv_2])

        assert len(result) == 3
        assert result["identifier"].tolist() == ["id-a", "id-b", "id-c"]
        assert result["value_in_cents"].tolist() == [-10000, -4990, -3500]
        assert result.loc[2, "description"] == "Assinatura Streaming"

    @pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252", "latin-1"])
    def test_auto_detects_common_csv_encodings(
        self, tmp_path: Path, encoding: str
    ) -> None:
        csv_content = (
            "Data,Valor,Identificador,Descrição\n"
            "20/03/2026,-18.50,id-enc-1,Transferência enviada - Padaria São João\n"
        )
        csv_file = tmp_path / f"extrato_{encoding}.csv"
        csv_file.write_bytes(csv_content.encode(encoding))

        raw_df = read_raw_nubank_csv(csv_file)
        parsed_df = parse_nubank_dataframe(raw_df)

        assert "Descrição" in raw_df.columns
        assert (
            parsed_df.loc[0, "description"]
            == "Transferência enviada - Padaria São João"
        )
        assert parsed_df.loc[0, "value_in_cents"] == -1850

    def test_raises_file_not_found_for_missing_csv(self, tmp_path: Path) -> None:
        missing = tmp_path / "inexistente.csv"

        with pytest.raises(FileNotFoundError):
            read_raw_nubank_csv(missing)

    def test_raises_value_error_for_completely_empty_file(self, tmp_path: Path) -> None:
        empty_file = tmp_path / "vazio.csv"
        empty_file.write_text("", encoding="utf-8")

        with pytest.raises(ValueError, match="vazio"):
            read_raw_nubank_csv(empty_file)

    def test_raises_value_error_when_file_list_is_empty(self) -> None:
        with pytest.raises(ValueError, match="ao menos um arquivo"):
            load_nubank_csv([])
