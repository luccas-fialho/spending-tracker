"""Motor de regras baseado em JSON externo com normalização e especificidade."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import json
from pathlib import Path
import re
import unicodedata

FALLBACK_CATEGORY = "Outros"

_NON_ALPHANUMERIC_RE = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class CompiledRule:
    """Representa uma regra compilada com expressão de palavra inteira e especificidade."""

    category: str
    normalized_keyword: str
    pattern: re.Pattern[str]
    specificity: tuple[int, int]


def normalize_text(text: str) -> str:
    """Normaliza texto para minúsculas, sem acentos e sem caracteres especiais."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    without_accents = "".join(
        char for char in decomposed if unicodedata.category(char) != "Mn"
    )
    return _NON_ALPHANUMERIC_RE.sub(" ", without_accents).strip()


def compile_rules(rules: Mapping[str, Sequence[str]]) -> list[CompiledRule]:
    """Valida e compila um mapeamento de categorias para expressões de palavra inteira."""
    if not isinstance(rules, Mapping):
        raise ValueError("As regras devem ser um mapeamento de categoria para lista.")

    compiled: list[CompiledRule] = []
    seen: set[tuple[str, str]] = set()

    for raw_category, keywords in rules.items():
        if not isinstance(raw_category, str) or not raw_category.strip():
            raise ValueError("Nome de categoria inválido ou vazio nas regras.")
        category = raw_category.strip()

        if not isinstance(keywords, Sequence) or isinstance(keywords, (str, bytes)):
            raise ValueError(
                f"As palavras-chave da categoria '{category}' devem estar em uma lista."
            )

        for raw_keyword in keywords:
            if not isinstance(raw_keyword, str):
                raise ValueError(
                    f"Palavra-chave não textual na categoria '{category}': {raw_keyword!r}"
                )
            normalized = normalize_text(raw_keyword)
            if not normalized:
                raise ValueError(
                    f"Palavra-chave vazia após normalização na categoria '{category}': {raw_keyword!r}"
                )

            rule_key = (category, normalized)
            if rule_key in seen:
                continue
            seen.add(rule_key)

            word_count = len(normalized.split())
            specificity = (word_count, len(normalized))
            pattern = re.compile(rf"\b{re.escape(normalized)}\b")
            compiled.append(
                CompiledRule(
                    category=category,
                    normalized_keyword=normalized,
                    pattern=pattern,
                    specificity=specificity,
                )
            )

    return compiled


def match_category_by_rules(
    description: str,
    compiled_rules: Sequence[CompiledRule],
) -> str | None:
    """Classifica uma descrição pelas regras compiladas.

    Retorna:
    - O nome da categoria vencedora quando há maior especificidade única;
    - ``"Outros"`` quando ocorre empate exato de especificidade entre categorias
      diferentes (independente da ordem do JSON e sem acionar LLM);
    - ``None`` quando nenhuma regra casa com a descrição.
    """
    normalized_description = normalize_text(description)
    if not normalized_description or not compiled_rules:
        return None

    matches = [
        rule
        for rule in compiled_rules
        if rule.pattern.search(normalized_description) is not None
    ]
    if not matches:
        return None

    max_specificity = max(rule.specificity for rule in matches)
    winning_categories = {
        rule.category for rule in matches if rule.specificity == max_specificity
    }

    if len(winning_categories) == 1:
        return next(iter(winning_categories))

    return FALLBACK_CATEGORY


def load_rules_from_json(file_path: str | Path) -> dict[str, list[str]]:
    """Lê e valida um arquivo JSON externo contendo regras de categorização."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo de regras JSON não encontrado: {path}")

    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON inválido no arquivo de regras: {path}") from exc

    if not isinstance(payload, dict):
        raise ValueError(
            "O arquivo JSON de regras deve conter um objeto mapeando categorias para listas."
        )

    compile_rules(payload)
    return {
        category.strip(): list(keywords) for category, keywords in payload.items()
    }
