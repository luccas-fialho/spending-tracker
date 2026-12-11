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
    share_basis_points: int  # participação no total em centésimos de %, 0 a 10000


class TransactionItem(BaseModel):
    """Transação individual pertencente ao mês selecionado."""

    identifier: str
    iso_date: str
    formatted_date: str
    value_in_cents: int
    formatted_value: str
    description: str
    title: str  # nome legível da contraparte (sem banco, agência e documento)
    kind_label: str  # tipo curto da transação, ex.: "Pix enviado"; vazio se desconhecido
    category: str


class MonthComparison(BaseModel):
    """Gasto do mês anterior para comparação com o mês selecionado."""

    display_label: str
    total_net_expense_in_cents: int
    formatted_total_net_expense: str
    difference_in_cents: int  # positivo = gastou mais no mês selecionado
    formatted_difference: str  # valor absoluto da diferença em R$


class MonthlyDashboardResponse(BaseModel):
    """Payload consolidado do painel mensal (resumo, transações e gráfico Plotly)."""

    year: int
    month: int
    month_label: str
    display_label: str
    total_net_expense_in_cents: int
    formatted_total_net_expense: str
    total_inflow_in_cents: int
    formatted_total_inflow: str
    total_outflow_in_cents: int
    formatted_total_outflow: str
    balance_in_cents: int
    formatted_balance: str
    comparison: MonthComparison | None
    categories: list[CategoryExpenseItem]
    transactions: list[TransactionItem]
    pace_chart: dict[str, Any]
