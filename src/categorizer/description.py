"""Extração da contraparte de descrições do extrato Nubank para classificação.

As descrições de Pix do Nubank trazem, além do nome de quem recebeu/enviou,
o documento (CPF mascarado ou CNPJ), o banco, a agência e a conta. Classificar
o texto inteiro gera falsos positivos (ex.: a regra ``mercado`` casando com o
banco "MERCADO PAGO IP LTDA."). Este módulo isola apenas a contraparte.
"""

from dataclasses import dataclass
import re

from src.categorizer.rules import normalize_text

# Prefixos (já normalizados) de descrições no formato "TIPO - CONTRAPARTE - ...".
_COUNTERPARTY_PREFIXES: tuple[str, ...] = (
    "transferencia enviada",
    "transferencia recebida",
    "compra no debito",
    "pagamento de boleto",
)

_TRANSFER_PREFIXES: tuple[str, ...] = (
    "transferencia enviada",
    "transferencia recebida",
)

# CPF mascarado pelo Nubank, ex.: "•••.123.456-••".
_MASKED_CPF_RE = re.compile(r"^[•*]{3}\.\d{3}\.\d{3}-[•*]{2}$")

# Tokens compostos só por dígitos e pontuação (números de loja, CNPJ/CPF de MEI).
_NUMERIC_TOKEN_RE = re.compile(r"(?<!\S)[\d.,/\-]+(?!\S)")

_SEGMENT_SEPARATOR = " - "


@dataclass(frozen=True)
class ParsedDescription:
    """Descrição decomposta para classificação.

    - ``classification_text``: texto usado nas regras e no LLM (só a contraparte,
      quando o formato é reconhecido; senão a descrição original).
    - ``is_person_transfer``: transferência de/para pessoa física (CPF mascarado).
    - ``is_pix``: a transação foi feita via Pix (enviada ou recebida).
    """

    classification_text: str
    is_person_transfer: bool
    is_pix: bool = False


def _strip_numeric_tokens(text: str) -> str:
    """Remove números soltos (filial, CNPJ/CPF embutido) e espaços repetidos."""
    without_numbers = _NUMERIC_TOKEN_RE.sub(" ", text)
    return " ".join(without_numbers.split())


def parse_description(description: str) -> ParsedDescription:
    """Decompõe uma descrição do extrato em texto classificável e tipo de transferência."""
    original = str(description).strip()
    segments = [segment.strip() for segment in original.split(_SEGMENT_SEPARATOR)]

    if len(segments) < 2:
        return ParsedDescription(classification_text=original, is_person_transfer=False)

    kind = normalize_text(segments[0])
    if not kind.startswith(_COUNTERPARTY_PREFIXES):
        return ParsedDescription(classification_text=original, is_person_transfer=False)

    counterparty = _strip_numeric_tokens(segments[1]) or segments[1]
    is_pix = kind.startswith(_TRANSFER_PREFIXES) and "pix" in kind.split()
    is_person = kind.startswith(_TRANSFER_PREFIXES) and any(
        _MASKED_CPF_RE.match(segment) for segment in segments[2:]
    )
    return ParsedDescription(
        classification_text=counterparty,
        is_person_transfer=is_person,
        is_pix=is_pix,
    )

