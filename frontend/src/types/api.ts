// Contratos tipados espelhando os schemas Pydantic da API FastAPI.

export interface AvailableMonthItem {
  year: number;
  month: number;
  month_label: string;
  display_label: string;
}

export interface ImportCsvResponse {
  files_processed: number;
  transactions_parsed: number;
  new_records_saved: number;
  total_stored_transactions: number;
  available_months: AvailableMonthItem[];
}

export interface RecategorizeResponse {
  total_transactions: number;
  changed_transactions: number;
}

export interface CategoryExpenseItem {
  category: string;
  net_expense_in_cents: number;
  formatted_net_expense: string;
  transaction_count: number;
  percentage_label: string;
  share_basis_points: number;
}

export interface TransactionItem {
  identifier: string;
  iso_date: string;
  formatted_date: string;
  value_in_cents: number;
  formatted_value: string;
  description: string;
  title: string;
  kind_label: string;
  category: string;
}

export interface MonthComparison {
  display_label: string;
  total_net_expense_in_cents: number;
  formatted_total_net_expense: string;
  difference_in_cents: number;
  formatted_difference: string;
}

export interface PlotlyFigurePayload {
  data: Record<string, unknown>[];
  layout?: Record<string, unknown>;
}

export interface MonthlyDashboardResponse {
  year: number;
  month: number;
  month_label: string;
  display_label: string;
  total_net_expense_in_cents: number;
  formatted_total_net_expense: string;
  total_inflow_in_cents: number;
  formatted_total_inflow: string;
  total_outflow_in_cents: number;
  formatted_total_outflow: string;
  balance_in_cents: number;
  formatted_balance: string;
  comparison: MonthComparison | null;
  categories: CategoryExpenseItem[];
  transactions: TransactionItem[];
  pace_chart: PlotlyFigurePayload;
}
