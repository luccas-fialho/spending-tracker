"""Pipeline puro de categorização híbrida de transações em DataFrame."""

from collections.abc import Mapping, Sequence

import pandas as pd

from src.categorizer.llm import LLMClassifier, classify_with_llm_fallback, ensure_closed_categories
from src.categorizer.rules import CompiledRule, compile_rules, match_category_by_rules
from src.schema import (
    STANDARD_COLUMNS,
    create_empty_transactions_dataframe,
    validate_transactions_dataframe,
)


def build_allowed_categories(
    rules: Mapping[str, Sequence[str]],
    extra_categories: Sequence[str] | None = None,
) -> tuple[str, ...]:
    """Monta a lista fechada de categorias a partir das regras e extras opcionais."""
    combined: list[str] = list(rules.keys())
    if extra_categories is not None:
        combined.extend(extra_categories)
    return ensure_closed_categories(combined)


def categorize_description(
    description: str,
    compiled_rules: Sequence[CompiledRule],
    allowed_categories: Sequence[str],
    llm_classifier: LLMClassifier | None = None,
) -> str:
    """Aplica regras JSON primeiro, depois fallback via LLM e por fim ``'Outros'``."""
    rule_category = match_category_by_rules(description, compiled_rules)
    if rule_category is not None:
        return rule_category

    return classify_with_llm_fallback(
        description,
        allowed_categories,
        llm_classifier=llm_classifier,
    )


def categorize_transactions(
    df: pd.DataFrame,
    rules: Mapping[str, Sequence[str]],
    *,
    llm_classifier: LLMClassifier | None = None,
    allowed_categories: Sequence[str] | None = None,
    overwrite_existing: bool = False,
) -> pd.DataFrame:
    """Categoriza transações de um DataFrame padronizado sem mutar a entrada.

    Por padrão (``overwrite_existing=False``), preserva categorias já preenchidas
    (ex.: carregadas do SQLite) para não reprocessar transações no LLM.
    Descrições idênticas no mesmo lote reutilizam o resultado calculado.
    """
    validate_transactions_dataframe(df)
    compiled_rules = compile_rules(rules)
    closed_categories = build_allowed_categories(
        rules,
        extra_categories=allowed_categories,
    )

    if df.empty:
        return create_empty_transactions_dataframe()

    result = df.loc[:, list(STANDARD_COLUMNS)].copy()
    batch_cache: dict[str, str] = {}
    resolved_categories: list[str] = []

    for description, existing_category in zip(
        result["description"],
        result["category"],
    ):
        cleaned_existing = str(existing_category).strip()
        if not overwrite_existing and cleaned_existing != "":
            resolved_categories.append(cleaned_existing)
            continue

        cache_key = str(description).strip()
        if cache_key not in batch_cache:
            batch_cache[cache_key] = categorize_description(
                cache_key,
                compiled_rules,
                closed_categories,
                llm_classifier=llm_classifier,
            )
        resolved_categories.append(batch_cache[cache_key])

    result["category"] = pd.Series(
        resolved_categories,
        index=result.index,
        dtype="str",
    )
    return result
