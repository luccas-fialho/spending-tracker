"""Contrato desacoplado de LLM e validação de fallback para categorização."""

from collections.abc import Mapping, Sequence
from typing import Protocol, runtime_checkable

from src.categorizer.rules import FALLBACK_CATEGORY, normalize_text

DEFAULT_LLM_TEMPERATURE: float = 0.0

# Quantidade máxima de descrições enviadas por requisição em modo lote.
DEFAULT_LLM_BATCH_SIZE: int = 50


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


@runtime_checkable
class BatchLLMClassifier(Protocol):
    """Extensão opcional do contrato: classifica várias descrições em uma chamada.

    Útil para APIs com limite de requisições por minuto (ex.: cota gratuita do
    Gemini). Descrições ausentes no retorno caem no fallback ``'Outros'``.
    """

    def classify_batch(
        self,
        descriptions: Sequence[str],
        categories: Sequence[str],
        *,
        temperature: float = DEFAULT_LLM_TEMPERATURE,
    ) -> Mapping[str, str | None]:
        """Retorna um mapeamento descrição -> categoria (ou ``None``)."""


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

    return coerce_llm_response(raw_response, closed_categories)


def coerce_llm_response(
    raw_response: object,
    closed_categories: Sequence[str],
) -> str:
    """Valida a resposta do LLM contra a lista fechada, com fallback ``'Outros'``."""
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


def classify_many_with_llm_fallback(
    descriptions: Sequence[str],
    categories: Sequence[str],
    llm_classifier: LLMClassifier | None = None,
    *,
    batch_size: int = DEFAULT_LLM_BATCH_SIZE,
) -> dict[str, str]:
    """Classifica várias descrições, usando o modo lote quando o adaptador oferece.

    Sem suporte a lote, chama ``classify`` uma vez por descrição. Qualquer falha
    (exceção, item ausente ou categoria inválida) resulta em ``'Outros'``.
    """
    if batch_size < 1:
        raise ValueError("O tamanho do lote deve ser pelo menos 1.")

    unique_descriptions = list(
        dict.fromkeys(item.strip() for item in descriptions if item.strip())
    )
    results: dict[str, str] = {}
    if not unique_descriptions:
        return results

    if llm_classifier is None or not isinstance(llm_classifier, BatchLLMClassifier):
        for description in unique_descriptions:
            results[description] = classify_with_llm_fallback(
                description,
                categories,
                llm_classifier=llm_classifier,
            )
        return results

    closed_categories = ensure_closed_categories(categories)
    for start in range(0, len(unique_descriptions), batch_size):
        chunk = unique_descriptions[start : start + batch_size]
        try:
            raw_answers = llm_classifier.classify_batch(
                chunk,
                closed_categories,
                temperature=DEFAULT_LLM_TEMPERATURE,
            )
        except Exception:
            raw_answers = {}
        if not isinstance(raw_answers, Mapping):
            raw_answers = {}
        for description in chunk:
            results[description] = coerce_llm_response(
                raw_answers.get(description),
                closed_categories,
            )
    return results
