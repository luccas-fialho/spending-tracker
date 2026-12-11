"""Pipeline puro de categorização híbrida de transações em DataFrame."""

from collections.abc import Mapping, Sequence

import pandas as pd

from src.categorizer.description import parse_description
from src.categorizer.llm import (
    LLMClassifier,
    classify_many_with_llm_fallback,
    classify_with_llm_fallback,
    ensure_closed_categories,
)
from src.categorizer.rules import (
    FALLBACK_CATEGORY,
    CompiledRule,
    compile_rules,
    match_category_by_rules,
)
from src.schema import (
    STANDARD_COLUMNS,
    create_empty_transactions_dataframe,
    validate_transactions_dataframe,
)

# Categoria atribuída a transferências de/para pessoa física (CPF mascarado),
# sem consultar regras nem LLM: nomes de pessoas nunca saem da máquina.
TRANSFER_CATEGORY = "Transferências"

# Pix para empresas que nem regras nem LLM identificaram (ex.: intermediadores
# de pagamento) ficam aqui em vez de ``'Outros'``.
PIX_CATEGORY = "Pix"


def apply_pix_fallback(category: str, description: str) -> str:
    """Troca ``'Outros'`` por ``'Pix'`` quando a transação foi feita via Pix."""
    if category == FALLBACK_CATEGORY and parse_description(description).is_pix:
        return PIX_CATEGORY
    return category


def build_allowed_categories(
    rules: Mapping[str, Sequence[str]],
    extra_categories: Sequence[str] | None = None,
) -> tuple[str, ...]:
    """Monta a lista fechada de categorias a partir das regras e extras opcionais."""
    combined: list[str] = list(rules.keys())
    if extra_categories is not None:
        combined.extend(extra_categories)
    return ensure_closed_categories(combined)


def categorize_without_llm(
    description: str,
    compiled_rules: Sequence[CompiledRule],
) -> tuple[str | None, str]:
    """Aplica as etapas locais (transferência estrutural e regras JSON).

    Retorna ``(categoria, texto_classificavel)``; a categoria é ``None`` quando
    a transação precisa seguir para o LLM.
    """
    parsed = parse_description(description)
    if parsed.is_person_transfer:
        return TRANSFER_CATEGORY, parsed.classification_text

    rule_category = match_category_by_rules(
        parsed.classification_text,
        compiled_rules,
    )
    return rule_category, parsed.classification_text


def categorize_description(
    description: str,
    compiled_rules: Sequence[CompiledRule],
    allowed_categories: Sequence[str],
    llm_classifier: LLMClassifier | None = None,
) -> str:
    """Aplica etapas locais primeiro, depois fallback via LLM e por fim ``'Outros'``."""
    local_category, classification_text = categorize_without_llm(
        description,
        compiled_rules,
    )
    if local_category is not None:
        return apply_pix_fallback(local_category, description)

    llm_category = classify_with_llm_fallback(
        classification_text,
        allowed_categories,
        llm_classifier=llm_classifier,
    )
    return apply_pix_fallback(llm_category, description)


def categorize_transactions(
    df: pd.DataFrame,
    rules: Mapping[str, Sequence[str]],
    *,
    llm_classifier: LLMClassifier | None = None,
    allowed_categories: Sequence[str] | None = None,
    overwrite_existing: bool = False,
) -> pd.DataFrame:
    """Categoriza transações de um DataFrame padronizado sem mutar a entrada.

    Etapas, nesta ordem:
    1. Pix/TED de ou para pessoa física -> ``'Transferências'``;
    2. regras JSON aplicadas apenas à contraparte (sem banco/agência/conta);
    3. LLM (em lote, quando o adaptador suporta) para o que sobrou;
    4. ``'Outros'`` como fallback final, ou ``'Pix'`` se a transação foi via Pix.

    Por padrão (``overwrite_existing=False``), preserva categorias já preenchidas
    (ex.: carregadas do SQLite) para não reprocessar transações no LLM.
    Textos classificáveis idênticos no mesmo lote vão ao LLM uma única vez.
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

    # Cada posição guarda a categoria final ou o texto pendente de LLM.
    resolved: list[str | None] = []
    pending_texts: list[str | None] = []
    preserved: list[bool] = []

    for description, existing_category in zip(
        result["description"],
        result["category"],
    ):
        cleaned_existing = str(existing_category).strip()
        if not overwrite_existing and cleaned_existing != "":
            resolved.append(cleaned_existing)
            pending_texts.append(None)
            preserved.append(True)
            continue

        local_category, classification_text = categorize_without_llm(
            str(description),
            compiled_rules,
        )
        resolved.append(local_category)
        preserved.append(False)
        pending_texts.append(None if local_category is not None else classification_text)

    llm_answers = classify_many_with_llm_fallback(
        [text for text in pending_texts if text is not None],
        closed_categories,
        llm_classifier=llm_classifier,
    )

    final_categories: list[str] = []
    for category, text, description, is_preserved in zip(
        resolved,
        pending_texts,
        result["description"],
        preserved,
    ):
        if is_preserved:
            final_categories.append(str(category))
            continue
        computed = (
            category
            if category is not None
            else llm_answers.get(str(text).strip(), FALLBACK_CATEGORY)
        )
        final_categories.append(apply_pix_fallback(computed, str(description)))

    result["category"] = pd.Series(
        final_categories,
        index=result.index,
        dtype="str",
    )
    return result
