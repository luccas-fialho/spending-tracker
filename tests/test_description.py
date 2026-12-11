"""Testes da extração de contraparte das descrições do extrato Nubank."""

import pytest

from src.categorizer.description import describe_for_display, parse_description

# Dados fictícios no formato real do extrato Nubank.
PIX_TO_PERSON = (
    "Transferência enviada pelo Pix - Fulano de Tal - •••.123.456-•• - "
    "MERCADO PAGO IP LTDA. (0323) Agência: 1 Conta: 1234567-8"
)
PIX_FROM_PERSON_OPEN_BANKING = (
    "Transferência recebida pelo Pix via Open Banking - CICLANA SOUZA - "
    "•••.987.654-•• - BCO EXEMPLO S.A. (0999) Agência: 10 Conta: 99-1"
)
PIX_TO_COMPANY = (
    "Transferência enviada pelo Pix - RESTAURANTE FICTICIO LTDA - "
    "12.345.678/0001-90 - MERCADO PAGO IP LTDA. (0323) Agência: 1 Conta: 2-0"
)


class TestParseDescription:
    """Separação entre contraparte, documento e dados bancários."""

    def test_pix_to_person_is_structural_transfer(self) -> None:
        parsed = parse_description(PIX_TO_PERSON)
        assert parsed.is_person_transfer is True
        assert parsed.classification_text == "Fulano de Tal"

    def test_incoming_open_banking_pix_from_person_is_transfer(self) -> None:
        parsed = parse_description(PIX_FROM_PERSON_OPEN_BANKING)
        assert parsed.is_person_transfer is True
        assert parsed.classification_text == "CICLANA SOUZA"

    def test_pix_to_company_keeps_only_counterparty_without_bank(self) -> None:
        parsed = parse_description(PIX_TO_COMPANY)
        assert parsed.is_person_transfer is False
        assert parsed.classification_text == "RESTAURANTE FICTICIO LTDA"
        assert "MERCADO" not in parsed.classification_text

    @pytest.mark.parametrize(
        ("description", "expected"),
        [
            ("Compra no débito - LOJA EXEMPLO 169", "LOJA EXEMPLO"),
            (
                "Transferência enviada pelo Pix - 11.222.333 MARIA MEI - "
                "11.222.333/0001-44 - BANCO X (0001) Agência: 1 Conta: 1-1",
                "MARIA MEI",
            ),
            (
                "Transferência enviada pelo Pix - JOSE SERVICOS 12345678901 - "
                "11.222.333/0001-44 - BANCO X",
                "JOSE SERVICOS",
            ),
        ],
    )
    def test_strips_numeric_tokens_from_counterparty(
        self, description: str, expected: str
    ) -> None:
        parsed = parse_description(description)
        assert parsed.is_person_transfer is False
        assert parsed.classification_text == expected

    @pytest.mark.parametrize(
        "description",
        [
            "Pagamento de fatura",
            "Crédito em conta",
            "Compra Cartão - UBER*EATS",
            "Transferência Pix - Pessoa Física",
        ],
    )
    def test_unknown_formats_keep_original_description(self, description: str) -> None:
        parsed = parse_description(description)
        assert parsed.classification_text == description
        assert parsed.is_person_transfer is False


class TestIsPix:
    """Identificação de transações feitas via Pix."""

    @pytest.mark.parametrize(
        ("description", "expected"),
        [
            (PIX_TO_COMPANY, True),
            (PIX_TO_PERSON, True),
            (PIX_FROM_PERSON_OPEN_BANKING, True),
            ("Transferência enviada - EMPRESA X - 11.222.333/0001-44 - BANCO", False),
            ("Compra no débito - LOJA EXEMPLO", False),
            ("Transferência Pix - Pessoa Física", False),
        ],
    )
    def test_detects_pix(self, description: str, expected: bool) -> None:
        assert parse_description(description).is_pix is expected


class TestDescribeForDisplay:
    """Título legível e tipo curto para exibição na interface."""

    @pytest.mark.parametrize(
        ("description", "title", "kind_label"),
        [
            (PIX_TO_COMPANY, "Restaurante Ficticio Ltda", "Pix enviado"),
            (PIX_FROM_PERSON_OPEN_BANKING, "Ciclana Souza", "Pix recebido"),
            ("Compra no débito - LOJA DA ESQUINA 12", "Loja da Esquina 12", "Compra no débito"),
            ("Transferência enviada pelo Pix - EMPRESA S.A. - 1 - B", "Empresa S.A.", "Pix enviado"),
            (
                "Transferência enviada pelo Pix - 11.222.333 MARIA MEI 12345678901 - X",
                "Maria Mei",
                "Pix enviado",
            ),
            ("Pagamento de fatura", "Pagamento de fatura", ""),
            ("Compra Cartão - UBER*EATS", "Compra Cartão - UBER*EATS", ""),
        ],
    )
    def test_splits_title_and_kind(
        self, description: str, title: str, kind_label: str
    ) -> None:
        display = describe_for_display(description)
        assert display.title == title
        assert display.kind_label == kind_label
