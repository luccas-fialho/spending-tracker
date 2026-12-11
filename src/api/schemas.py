"""Schemas Pydantic para contratos HTTP da API FastAPI."""

from typing import Any

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Status operacional da API e modo de LLM ativo."""

    status: str
    llm_provider: str


class AvailableMonthItem(BaseModel):
    """Representa um mês disponível com transações importadas."""

    year: int
    month: int
    month_label: str
    display_label: str


class ImportCsvResponse(BaseModel):
    """Resumo retornado após upload, deduplicação e categorização de extratos CSV."""

    files_processed: int
    transactions_parsed: int
    new_records_saved: int
    total_stored_transactions: int
    available_months: list[AvailableMonthItem]


class RecategorizeResponse(BaseModel):
    """Resumo da reclassificação de todas as transações já armazenadas."""

    total_transactions: int
    changed_transactions: int


class CategoryExpenseItem(BaseModel):
    """Gasto líquido agregado de uma categoria dentro do mês selecionado."""

    category: str
    net_expense_in_cents: int
    formatted_net_expense: str
    transaction_count: int
    percentage_label: str


class TransactionItem(BaseModel):
    """Transação individual pertencente ao mês selecionado."""

    identifier: str
    iso_date: str
    formatted_date: str
    value_in_cents: int
    formatted_value: str
    description: str
    category: str


class MonthlyDashboardResponse(BaseModel):
    """Payload consolidado do painel mensal (resumo, transações e gráficos Plotly)."""

    year: int
    month: int
    month_label: str
    display_label: str
    total_net_expense_in_cents: int
    formatted_total_net_expense: str
    categories: list[CategoryExpenseItem]
    transactions: list[TransactionItem]
    bar_chart: dict[str, Any]
    donut_chart: dict[str, Any]
