"""Testes unitários para o módulo de categorização híbrida (regras JSON + LLM)."""

import json
from collections.abc import Sequence
from pathlib import Path

import pandas as pd
import pytest

from src.categorizer.hybrid import build_allowed_categories, categorize_transactions
from src.categorizer.llm import (
    LLMClassifier,
    classify_many_with_llm_fallback,
    classify_with_llm_fallback,
)
from src.categorizer.rules import (
    FALLBACK_CATEGORY,
    compile_rules,
    load_rules_from_json,
    match_category_by_rules,
    normalize_text,
)
from src.parser.nubank import parse_nubank_dataframe
from src.schema import STANDARD_COLUMNS, create_empty_transactions_dataframe
from src.storage.sqlite import load_transactions, save_transactions


class SpyLLMClassifier:
    """Implementação fake/spy do contrato LLMClassifier para testes determinísticos."""

    def __init__(
        self,
        responses: dict[str, str | None] | None = None,
        default_response: str | None = None,
        error_to_raise: Exception | None = None,
    ) -> None:
        self.responses = responses or {}
        self.default_response = default_response
        self.error_to_raise = error_to_raise
        self.calls: list[tuple[str, tuple[str, ...], float]] = []

    def classify(
        self,
        description: str,
        categories: Sequence[str],
        *,
        temperature: float = 0.0,
    ) -> str | None:
        self.calls.append((description, tuple(categories), temperature))
        if self.error_to_raise is not None:
            raise self.error_to_raise
        if description in self.responses:
            return self.responses[description]
        return self.default_response


class TestNormalizeText:
    """Testes para normalização textual de descrições e palavras-chave."""

    @pytest.mark.parametrize(
        ("raw_text", "expected"),
        [
            ("Padaria Pão de Açúcar", "padaria pao de acucar"),
            ("COMPRA CARTÃO - UBER*TRIP_BR", "compra cartao uber trip br"),
            ("  Transferência   Pix / São-Paulo!! ", "transferencia pix sao paulo"),
            ("99POP*Viagem #123", "99pop viagem 123"),
            ("---***///", ""),
        ],
    )
    def test_lowercases_strips_accents_and_replaces_special_chars(
        self, raw_text: str, expected: str
    ) -> None:
        assert normalize_text(raw_text) == expected


class TestRulesMatchingAndSpecificity:
    """Testes de busca por palavra inteira, prioridade por especificidade e empates."""

    def test_matches_whole_words_only_avoiding_partial_substrings(self) -> None:
        rules = compile_rules(
            {
                "Transporte": ["uber", "metro"],
                "Moradia": ["gas"],
            }
        )

        # Matches válidos com delimitadores variados e acentos
        assert match_category_by_rules("PAG*UBER_TRIP", rules) == "Transporte"
        assert match_category_by_rules("Bilhete Metrô SP", rules) == "Transporte"
        assert match_category_by_rules("Conta de Gás", rules) == "Moradia"

        # Falsos positivos clássicos que não devem casar por substring parcial
        assert match_category_by_rules("Hotel em Uberlândia", rules) is None
        assert match_category_by_rules("Termômetro Digital", rules) is None
        assert match_category_by_rules("Gastos Diversos", rules) is None

    def test_prioritizes_more_specific_multi_word_and_longer_rules_regardless_of_order(
        self,
    ) -> None:
        rules_transport_first = compile_rules(
            {
                "Transporte": ["uber"],
                "Alimentação": ["uber eats", "mercado"],
                "Compras": ["mercado livre", "supermercadovip"],
            }
        )
        rules_food_first = compile_rules(
            {
                "Alimentação": ["mercado", "uber eats"],
                "Compras": ["supermercadovip", "mercado livre"],
                "Transporte": ["uber"],
            }
        )

        for compiled in (rules_transport_first, rules_food_first):
            assert (
                match_category_by_rules("Compra Cartão - UBER*EATS", compiled)
                == "Alimentação"
            )
            assert (
                match_category_by_rules("Compra no débito - Uber Viagem", compiled)
                == "Transporte"
            )
            assert (
                match_category_by_rules("Pagamento Pix - Mercado Livre", compiled)
                == "Compras"
            )
            assert (
                match_category_by_rules("Mercado Bairro", compiled) == "Alimentação"
            )

    def test_longer_single_word_beats_shorter_single_word(self) -> None:
        compiled = compile_rules(
            {
                "Genérico": ["posto"],
                "Saúde": ["posto medico"],
                "Combustível": ["autoposto"],
            }
        )

        # Na descrição "Posto Autoposto BR", 'autoposto' (1 palavra, 9 chars) > 'posto' (1, 5)
        assert (
            match_category_by_rules("Posto Autoposto BR", compiled) == "Combustível"
        )

    def test_exact_specificity_tie_between_different_categories_returns_outros_order_independent(
        self,
    ) -> None:
        # 'metro' (1 palavra, 5 chars) vs 'steam' (1 palavra, 5 chars)
        rules_order_a = compile_rules(
            {
                "Transporte": ["metro"],
                "Lazer": ["steam"],
            }
        )
        rules_order_b = compile_rules(
            {
                "Lazer": ["steam"],
                "Transporte": ["metro"],
            }
        )

        assert (
            match_category_by_rules("Pagamento Metro Steam", rules_order_a)
            == FALLBACK_CATEGORY
        )
        assert (
            match_category_by_rules("Pagamento Metro Steam", rules_order_b)
            == FALLBACK_CATEGORY
        )

    def test_exact_specificity_tie_within_same_category_keeps_category(self) -> None:
        # 'padaria' (1, 7) e 'mercado' (1, 7) pertencem ambos a 'Alimentação'
        compiled = compile_rules(
            {
                "Alimentação": ["padaria", "mercado"],
            }
        )

        assert (
            match_category_by_rules("Padaria e Mercado Central", compiled)
            == "Alimentação"
        )


class TestLoadRulesFromJson:
    """Testes de leitura e validação do arquivo externo de regras JSON."""

    def test_loads_default_project_categories_json(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        default_json = project_root / "config" / "categories.json"

        rules = load_rules_from_json(default_json)
        compiled = compile_rules(rules)

        assert "Alimentação" in rules
        assert "Transporte" in rules
        assert match_category_by_rules("Compra - iFood", compiled) == "Alimentação"
        assert (
            match_category_by_rules("Compra - Mercado Livre", compiled) == "Compras"
        )

    def test_raises_file_not_found_when_json_does_not_exist(
        self, tmp_path: Path
    ) -> None:
        with pytest.raises(FileNotFoundError):
            load_rules_from_json(tmp_path / "inexistente.json")

    def test_raises_value_error_on_malformed_json(self, tmp_path: Path) -> None:
        bad_file = tmp_path / "invalido.json"
        bad_file.write_text("{invalido", encoding="utf-8")

        with pytest.raises(ValueError, match="JSON inválido"):
            load_rules_from_json(bad_file)

    @pytest.mark.parametrize(
        "invalid_payload",
        [
            ["lista", "no", "topo"],
            {"": ["ifood"]},
            {"Alimentação": "nao-e-lista"},
            {"Alimentação": [123]},
            {"Alimentação": ["***"]},
        ],
    )
    def test_raises_value_error_on_invalid_rules_structure(
        self, tmp_path: Path, invalid_payload: object
    ) -> None:
        bad_file = tmp_path / "estrutura_invalida.json"
        bad_file.write_text(json.dumps(invalid_payload), encoding="utf-8")

        with pytest.raises(ValueError):
            rules = load_rules_from_json(bad_file)
            compile_rules(rules)


class TestLLMContractAndFallback:
    """Testes do contrato desacoplado de LLM, lista fechada, temperature=0 e fallbacks."""

    def test_spy_satisfies_runtime_checkable_llm_protocol(self) -> None:
        spy = SpyLLMClassifier()
        assert isinstance(spy, LLMClassifier)

    def test_passes_closed_category_list_and_zero_temperature(self) -> None:
        spy = SpyLLMClassifier(default_response="Saúde")
        categories = ("Alimentação", "Saúde", "Outros")

        result = classify_with_llm_fallback(
            "Clínica Odontológica Sorriso",
            categories,
            llm_classifier=spy,
        )

        assert result == "Saúde"
        assert len(spy.calls) == 1
        desc, passed_categories, passed_temp = spy.calls[0]
        assert desc == "Clínica Odontológica Sorriso"
        assert passed_categories == ("Alimentação", "Saúde", "Outros")
        assert passed_temp == 0.0

    def test_normalizes_case_accent_and_whitespace_from_valid_llm_response(
        self,
    ) -> None:
        spy = SpyLLMClassifier(default_response="  alimentacao \n")
        categories = ("Alimentação", "Transporte", "Outros")

        result = classify_with_llm_fallback(
            "Bistrô Gourmet",
            categories,
            llm_classifier=spy,
        )

        assert result == "Alimentação"

    @pytest.mark.parametrize(
        "invalid_llm_output",
        [
            None,
            "",
            "   ",
            "Categoria Inventada Pelo LLM",
            "Acho que essa compra pertence a Alimentação ou Lazer",
        ],
    )
    def test_falls_back_to_outros_when_llm_returns_invalid_category(
        self, invalid_llm_output: str | None
    ) -> None:
        spy = SpyLLMClassifier(default_response=invalid_llm_output)
        categories = ("Alimentação", "Transporte", "Outros")

        result = classify_with_llm_fallback(
            "Transferência Pix - João Silva",
            categories,
            llm_classifier=spy,
        )

        assert result == FALLBACK_CATEGORY

    @pytest.mark.parametrize(
        "exception",
        [
            ConnectionError("Servidor Ollama offline"),
            TimeoutError("Timeout na API"),
            RuntimeError("Quota excedida"),
        ],
    )
    def test_falls_back_to_outros_when_llm_is_unavailable(
        self, exception: Exception
    ) -> None:
        spy = SpyLLMClassifier(error_to_raise=exception)
        categories = ("Alimentação", "Transporte", "Outros")

        result = classify_with_llm_fallback(
            "Estabelecimento Desconhecido",
            categories,
            llm_classifier=spy,
        )

        assert result == FALLBACK_CATEGORY

    def test_no_llm_mode_returns_outros_directly(self) -> None:
        result = classify_with_llm_fallback(
            "Estabelecimento Desconhecido",
            ("Alimentação", "Outros"),
            llm_classifier=None,
        )
        assert result == FALLBACK_CATEGORY


class TestCategorizeTransactionsDataFrame:
    """Testes da função pura DataFrame -> DataFrame de categorização híbrida."""

    def test_hybrid_flow_rules_ties_llm_and_final_fallback_without_mutating_input(
        self,
    ) -> None:
        raw_df = pd.DataFrame(
            {
                "Data": [
                    "01/03/2026",
                    "02/03/2026",
                    "03/03/2026",
                    "04/03/2026",
                    "05/03/2026",
                ],
                "Valor": ["-35.90", "-20.00", "-90.00", "-50.00", "-90.00"],
                "Identificador": ["id-1", "id-2", "id-3", "id-4", "id-5"],
                "Descrição": [
                    "Compra Cartão - UBER*EATS",
                    "Pagamento Metro Steam",
                    "Bistrô Chez Marie",
                    "Transferência Pix - Pessoa Física",
                    "Bistrô Chez Marie",
                ],
            }
        )
        df = parse_nubank_dataframe(raw_df)
        original_copy = df.copy(deep=True)

        rules = {
            "Transporte": ["uber", "metro"],
            "Alimentação": ["uber eats"],
            "Lazer": ["steam"],
        }
        spy = SpyLLMClassifier(
            responses={
                "Bistrô Chez Marie": "Alimentação",
                "Transferência Pix - Pessoa Física": "Categoria Inexistente",
            }
        )

        result = categorize_transactions(df, rules, llm_classifier=spy)

        # Não muta o DataFrame de entrada
        pd.testing.assert_frame_equal(df, original_copy)
        assert tuple(result.columns) == STANDARD_COLUMNS

        assert result["category"].tolist() == [
            "Alimentação",  # regra mais específica 'uber eats' > 'uber' (sem LLM)
            "Outros",  # empate exato 'metro' (1,5) == 'steam' (1,5) -> Outros (sem LLM!)
            "Alimentação",  # sem match em regra -> classificado pelo LLM
            "Outros",  # resposta inválida do LLM -> fallback final Outros
            "Alimentação",  # descrição idêntica reaproveita cache do lote (sem 2ª chamada LLM)
        ]

        # Garante que nem a regra específica, nem o empate, nem a descrição repetida gastaram LLM
        called_descriptions = [call[0] for call in spy.calls]
        assert called_descriptions == [
            "Bistrô Chez Marie",
            "Transferência Pix - Pessoa Física",
        ]
        assert all(call[2] == 0.0 for call in spy.calls)
        assert set(spy.calls[0][1]) == {
            "Transporte",
            "Alimentação",
            "Lazer",
            "Outros",
        }

    def test_skips_already_categorized_rows_by_default_and_reprocesses_when_requested(
        self,
    ) -> None:
        df = pd.DataFrame(
            {
                "identifier": pd.Series(["id-ja-salvo", "id-novo"], dtype="str"),
                "transaction_date": pd.to_datetime(
                    ["2026-03-01", "2026-03-02"], format="%Y-%m-%d"
                ),
                "value_in_cents": pd.Series([-4000, -6000], dtype="int64"),
                "description": pd.Series(
                    ["Loja Antiga Já Classificada", "Loja Nova Sem Regra"],
                    dtype="str",
                ),
                "category": pd.Series(["Lazer", ""], dtype="str"),
            }
        )
        rules = {"Alimentação": ["ifood"]}
        spy = SpyLLMClassifier(default_response="Alimentação")

        # Por padrão não reprocessa 'id-ja-salvo'
        partial = categorize_transactions(df, rules, llm_classifier=spy)
        assert partial["category"].tolist() == ["Lazer", "Alimentação"]
        assert [call[0] for call in spy.calls] == ["Loja Nova Sem Regra"]

        # Com overwrite_existing=True reclassifica todas as linhas
        spy_overwrite = SpyLLMClassifier(default_response="Alimentação")
        reclassified = categorize_transactions(
            df,
            rules,
            llm_classifier=spy_overwrite,
            overwrite_existing=True,
        )
        assert reclassified["category"].tolist() == ["Alimentação", "Alimentação"]
        assert len(spy_overwrite.calls) == 2

    def test_empty_dataframe_returns_empty_standardized_dataframe(self) -> None:
        empty_df = create_empty_transactions_dataframe()
        spy = SpyLLMClassifier()

        result = categorize_transactions(
            empty_df,
            {"Alimentação": ["ifood"]},
            llm_classifier=spy,
        )

        assert result.empty
        assert tuple(result.columns) == STANDARD_COLUMNS
        assert spy.calls == []

    def test_build_allowed_categories_always_includes_outros_without_duplicates(
        self,
    ) -> None:
        allowed = build_allowed_categories(
            {"Alimentação": ["ifood"], "Outros": ["tarifa"]},
            extra_categories=["Investimentos", "Alimentação"],
        )
        assert allowed == ("Alimentação", "Outros", "Investimentos")

    def test_end_to_end_pipeline_with_sqlite_avoids_reprocessing_llm_transactions(
        self, tmp_path: Path
    ) -> None:
        db_path = tmp_path / "organizador.db"
        rules = {"Transporte": ["uber"]}
        spy = SpyLLMClassifier(
            responses={
                "Cafeteria Artesanal": "Alimentação",
                "Livraria Cultura Viva": "Educação",
            }
        )

        # 1ª importação: 1 via regra ('Uber') + 1 via LLM ('Cafeteria Artesanal')
        batch_1 = parse_nubank_dataframe(
            pd.DataFrame(
                {
                    "Data": ["10/03/2026", "11/03/2026"],
                    "Valor": ["-22.00", "-18.50"],
                    "Identificador": ["id-uber-1", "id-cafe-1"],
                    "Descrição": ["Uber Viagem", "Cafeteria Artesanal"],
                }
            )
        )
        save_transactions(batch_1, db_path)
        categorized_1 = categorize_transactions(
            load_transactions(db_path),
            rules,
            llm_classifier=spy,
            allowed_categories=["Transporte", "Alimentação", "Educação"],
        )
        save_transactions(categorized_1, db_path)
        assert [call[0] for call in spy.calls] == ["Cafeteria Artesanal"]

        # 2ª importação sobreposta: 'id-cafe-1' repetido + 'id-livro-1' inédito
        batch_2 = parse_nubank_dataframe(
            pd.DataFrame(
                {
                    "Data": ["11/03/2026", "15/03/2026"],
                    "Valor": ["-18.50", "-79.90"],
                    "Identificador": ["id-cafe-1", "id-livro-1"],
                    "Descrição": ["Cafeteria Artesanal", "Livraria Cultura Viva"],
                }
            )
        )
        save_transactions(batch_2, db_path)
        categorized_2 = categorize_transactions(
            load_transactions(db_path),
            rules,
            llm_classifier=spy,
            allowed_categories=["Transporte", "Alimentação", "Educação"],
        )
        save_transactions(categorized_2, db_path)

        # 'Cafeteria Artesanal' NÃO foi reenviada ao LLM na 2ª importação!
        assert [call[0] for call in spy.calls] == [
            "Cafeteria Artesanal",
            "Livraria Cultura Viva",
        ]
        final_df = load_transactions(db_path)
        assert dict(zip(final_df["identifier"], final_df["category"])) == {
            "id-uber-1": "Transporte",
            "id-cafe-1": "Alimentação",
            "id-livro-1": "Educação",
        }


class SpyBatchLLMClassifier(SpyLLMClassifier):
    """Spy com suporte ao modo lote do contrato (``classify_batch``)."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        self.batch_calls: list[tuple[str, ...]] = []

    def classify_batch(
        self,
        descriptions: Sequence[str],
        categories: Sequence[str],
        *,
        temperature: float = 0.0,
    ) -> dict[str, str | None]:
        self.batch_calls.append(tuple(descriptions))
        if self.error_to_raise is not None:
            raise self.error_to_raise
        return {
            description: self.responses.get(description, self.default_response)
            for description in descriptions
        }


def _nubank_df(descriptions: list[str]) -> pd.DataFrame:
    """Monta DataFrame padronizado fictício com uma transação por descrição."""
    return parse_nubank_dataframe(
        pd.DataFrame(
            {
                "Data": ["01/03/2026"] * len(descriptions),
                "Valor": ["-10.00"] * len(descriptions),
                "Identificador": [f"id-{i}" for i in range(len(descriptions))],
                "Descrição": descriptions,
            }
        )
    )


class TestCounterpartyAwareCategorization:
    """Regras aplicadas só à contraparte, transferências estruturais e lote LLM."""

    PIX_PERSON = (
        "Transferência enviada pelo Pix - Fulano de Tal - •••.123.456-•• - "
        "MERCADO PAGO IP LTDA. (0323) Agência: 1 Conta: 1234567-8"
    )
    PIX_COMPANY_VIA_MERCADO_PAGO = (
        "Transferência enviada pelo Pix - LOJA DE SUPLEMENTOS FICTICIA - "
        "12.345.678/0001-90 - MERCADO PAGO IP LTDA. (0323) Agência: 1 Conta: 2-0"
    )

    def test_person_pix_goes_to_transfers_without_rules_or_llm(self) -> None:
        spy = SpyLLMClassifier(default_response="Alimentação")
        result = categorize_transactions(
            _nubank_df([self.PIX_PERSON]),
            {"Alimentação": ["mercado"]},
            llm_classifier=spy,
        )
        assert result["category"].tolist() == ["Transferências"]
        assert spy.calls == []

    def test_bank_name_in_pix_does_not_trigger_rules(self) -> None:
        spy = SpyLLMClassifier(default_response="Saúde")
        result = categorize_transactions(
            _nubank_df([self.PIX_COMPANY_VIA_MERCADO_PAGO]),
            {"Alimentação": ["mercado"], "Saúde": ["farmacia"]},
            llm_classifier=spy,
        )
        assert result["category"].tolist() == ["Saúde"]
        # Só o nome da contraparte vai ao LLM (sem CNPJ, banco, agência e conta)
        assert [call[0] for call in spy.calls] == ["LOJA DE SUPLEMENTOS FICTICIA"]

    def test_debit_purchases_from_same_chain_share_one_llm_answer(self) -> None:
        spy = SpyBatchLLMClassifier(default_response="Compras")
        result = categorize_transactions(
            _nubank_df(
                [
                    "Compra no débito - LOJA EXEMPLO 71",
                    "Compra no débito - LOJA EXEMPLO 169",
                ]
            ),
            {"Alimentação": ["ifood"], "Compras": ["shopee"]},
            llm_classifier=spy,
        )
        assert result["category"].tolist() == ["Compras", "Compras"]
        assert spy.batch_calls == [("LOJA EXEMPLO",)]
        assert spy.calls == []

    def test_batch_failure_and_invalid_answers_fall_back_to_outros(self) -> None:
        failing = SpyBatchLLMClassifier(error_to_raise=RuntimeError("Cota excedida"))
        result = categorize_transactions(
            _nubank_df(["Bistrô Fictício", "Pagamento de fatura"]),
            {"Fatura do cartão": ["pagamento de fatura"]},
            llm_classifier=failing,
        )
        assert result["category"].tolist() == ["Outros", "Fatura do cartão"]

        invalid = SpyBatchLLMClassifier(default_response="Categoria Inventada")
        result_invalid = categorize_transactions(
            _nubank_df(["Bistrô Fictício"]),
            {"Alimentação": ["ifood"]},
            llm_classifier=invalid,
        )
        assert result_invalid["category"].tolist() == ["Outros"]


class TestClassifyManyWithLlmFallback:
    """Divisão em lotes e validação da resposta em modo lote."""

    def test_splits_unique_descriptions_into_chunks(self) -> None:
        spy = SpyBatchLLMClassifier(default_response="Lazer")
        answers = classify_many_with_llm_fallback(
            ["A", "B", "A", "C", "  "],
            ("Lazer", "Outros"),
            llm_classifier=spy,
            batch_size=2,
        )
        assert answers == {"A": "Lazer", "B": "Lazer", "C": "Lazer"}
        assert spy.batch_calls == [("A", "B"), ("C",)]

    def test_missing_items_in_batch_answer_become_outros(self) -> None:
        class PartialBatch:
            def classify(self, description, categories, *, temperature=0.0):
                return None

            def classify_batch(self, descriptions, categories, *, temperature=0.0):
                return {"A": "lazer"}

        answers = classify_many_with_llm_fallback(
            ["A", "B"],
            ("Lazer", "Outros"),
            llm_classifier=PartialBatch(),
        )
        assert answers == {"A": "Lazer", "B": "Outros"}

    def test_without_llm_returns_outros_for_all(self) -> None:
        assert classify_many_with_llm_fallback(["A"], ("Lazer",), None) == {
            "A": "Outros"
        }


class TestPixFallbackCategory:
    """Pix que terminaria em 'Outros' vai para a categoria 'Pix'."""

    PIX_COMPANY = (
        "Transferência enviada pelo Pix - INTERMEDIADOR FICTICIO LTDA - "
        "12.345.678/0001-90 - BANCO EXEMPLO (0001) Agência: 1 Conta: 2-0"
    )
    PIX_PERSON = (
        "Transferência enviada pelo Pix - Fulano de Tal - •••.123.456-•• - "
        "BANCO EXEMPLO (0001) Agência: 1 Conta: 1234567-8"
    )

    def test_unidentified_pix_goes_to_pix_but_other_outros_stay(self) -> None:
        spy = SpyBatchLLMClassifier(default_response="Outros")
        result = categorize_transactions(
            _nubank_df(
                [
                    self.PIX_COMPANY,
                    self.PIX_PERSON,
                    "Compra no débito - LOJA DESCONHECIDA",
                ]
            ),
            {"Alimentação": ["ifood"]},
            llm_classifier=spy,
        )
        assert result["category"].tolist() == ["Pix", "Transferências", "Outros"]

    def test_identified_pix_keeps_llm_category(self) -> None:
        spy = SpyBatchLLMClassifier(default_response="Alimentação")
        result = categorize_transactions(
            _nubank_df([self.PIX_COMPANY]),
            {"Alimentação": ["ifood"]},
            llm_classifier=spy,
        )
        assert result["category"].tolist() == ["Alimentação"]

    def test_pix_without_llm_and_explicit_outros_rule_go_to_pix(self) -> None:
        result = categorize_transactions(
            _nubank_df([self.PIX_COMPANY]),
            {"Outros": ["intermediador ficticio"]},
        )
        assert result["category"].tolist() == ["Pix"]

    def test_preserved_category_is_not_changed_without_overwrite(self) -> None:
        df = _nubank_df([self.PIX_COMPANY])
        df["category"] = "Outros"
        result = categorize_transactions(df, {"Alimentação": ["ifood"]})
        assert result["category"].tolist() == ["Outros"]
