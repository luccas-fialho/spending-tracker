"""Contrato desacoplado de LLM e validação de fallback para categorização."""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from src.categorizer.rules import FALLBACK_CATEGORY, normalize_text

DEFAULT_LLM_TEMPERATURE: float = 0.0


@runtime_checkable
class LLMClassifier(Protocol):
    """Interface desacoplada para adaptadores de LLM (local, API ou mock)."""

    def classify(
        self,
        description: str,
        categories: Sequence[str],
        *,
        temperature: float = DEFAULT_LLM_TEMPERATURE,
    ) -> str | None:
        """Retorna uma categoria pertencente à lista fechada ou ``None``."""


def ensure_closed_categories(categories: Sequence[str]) -> tuple[str, ...]:
    """Garante uma tupla fechada, sem duplicatas e sempre contendo ``'Outros'``."""
    ordered: list[str] = []
    seen: set[str] = set()

    for raw_category in categories:
        cleaned = raw_category.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            ordered.append(cleaned)

    if FALLBACK_CATEGORY not in seen:
        ordered.append(FALLBACK_CATEGORY)

    return tuple(ordered)


def classify_with_llm_fallback(
    description: str,
    categories: Sequence[str],
    llm_classifier: LLMClassifier | None = None,
) -> str:
    """Classifica via LLM com ``temperature=0`` e cai em ``'Outros'`` em falhas."""
    closed_categories = ensure_closed_categories(categories)
    if llm_classifier is None:
        return FALLBACK_CATEGORY

    cleaned_description = description.strip()
    if not cleaned_description:
        return FALLBACK_CATEGORY

    try:
        raw_response = llm_classifier.classify(
            cleaned_description,
            closed_categories,
            temperature=DEFAULT_LLM_TEMPERATURE,
        )
    except Exception:
        return FALLBACK_CATEGORY

    if not isinstance(raw_response, str):
        return FALLBACK_CATEGORY

    candidate = raw_response.strip()
    if not candidate:
        return FALLBACK_CATEGORY

    if candidate in closed_categories:
        return candidate

    normalized_candidate = normalize_text(candidate)
    if not normalized_candidate:
        return FALLBACK_CATEGORY

    canonical_matches = [
        category
        for category in closed_categories
        if normalize_text(category) == normalized_candidate
    ]
    if len(canonical_matches) == 1:
        return canonical_matches[0]

    return FALLBACK_CATEGORY
