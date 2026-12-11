// Painel principal do Organizador de Gastos (seletor mensal, gráficos Plotly e tabela).

import { useCallback, useEffect, useMemo, useState } from "react";
import { CsvUploadPanel } from "./components/CsvUploadPanel";
import { PlotlyChart } from "./components/PlotlyChart";
import {
  fetchAvailableMonths,
  fetchMonthlyDashboard,
  recategorizeTransactions,
  uploadNubankCsvFiles,
} from "./services/apiClient";
import type {
  AvailableMonthItem,
  ImportCsvResponse,
  MonthlyDashboardResponse,
  RecategorizeResponse,
} from "./types/api";

const ALL_CATEGORIES_FILTER = "TODAS";

export function App() {
  const [availableMonths, setAvailableMonths] = useState<AvailableMonthItem[]>(
    [],
  );
  const [selectedMonthKey, setSelectedMonthKey] = useState<string>("");
  const [dashboard, setDashboard] = useState<MonthlyDashboardResponse | null>(
    null,
  );
  const [selectedCategory, setSelectedCategory] = useState<string>(
    ALL_CATEGORIES_FILTER,
  );
  const [isLoadingDashboard, setIsLoadingDashboard] = useState<boolean>(false);
  const [isUploading, setIsUploading] = useState<boolean>(false);
  const [isRecategorizing, setIsRecategorizing] = useState<boolean>(false);
  const [lastRecategorizeResult, setLastRecategorizeResult] =
    useState<RecategorizeResponse | null>(null);
  const [lastImportResult, setLastImportResult] =
    useState<ImportCsvResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const loadMonthData = useCallback(async (year: number, month: number) => {
    setIsLoadingDashboard(true);
    setErrorMessage(null);
    try {
      const data = await fetchMonthlyDashboard(year, month);
      setDashboard(data);
      setSelectedCategory(ALL_CATEGORIES_FILTER);
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Não foi possível carregar os dados do mês selecionado.",
      );
    } finally {
      setIsLoadingDashboard(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    const initialize = async () => {
      try {
        const months = await fetchAvailableMonths();
        if (!active) {
          return;
        }
        setAvailableMonths(months);
        if (months.length > 0) {
          const latest = months[months.length - 1];
          setSelectedMonthKey(latest.month_label);
          await loadMonthData(latest.year, latest.month);
        }
      } catch (error) {
        if (active) {
          setErrorMessage(
            error instanceof Error
              ? error.message
              : "Não foi possível conectar à API do Organizador de Gastos.",
          );
        }
      }
    };
    void initialize();
    return () => {
      active = false;
    };
  }, [loadMonthData]);

  const handleMonthSelection = (monthLabel: string) => {
    setSelectedMonthKey(monthLabel);
    const target = availableMonths.find(
      (item) => item.month_label === monthLabel,
    );
    if (target) {
      void loadMonthData(target.year, target.month);
    }
  };

  const handleUploadFiles = async (files: File[]) => {
    setIsUploading(true);
    setErrorMessage(null);
    try {
      const importResult = await uploadNubankCsvFiles(files);
      setLastImportResult(importResult);
      setAvailableMonths(importResult.available_months);

      if (importResult.available_months.length > 0) {
        const currentStillExists = importResult.available_months.find(
          (item) => item.month_label === selectedMonthKey,
        );
        const target =
          currentStillExists ??
          importResult.available_months[
            importResult.available_months.length - 1
          ];
        setSelectedMonthKey(target.month_label);
        await loadMonthData(target.year, target.month);
      }
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Falha ao importar os arquivos CSV.",
      );
    } finally {
      setIsUploading(false);
    }
  };

  const handleRecategorize = async () => {
    setIsRecategorizing(true);
    setErrorMessage(null);
    try {
      const result = await recategorizeTransactions();
      setLastRecategorizeResult(result);
      const current = availableMonths.find(
        (item) => item.month_label === selectedMonthKey,
      );
      if (current) {
        await loadMonthData(current.year, current.month);
      }
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Falha ao reclassificar as transações.",
      );
    } finally {
      setIsRecategorizing(false);
    }
  };

  const transactionCategories = useMemo(() => {
    if (!dashboard) {
      return [];
    }
    const seen = new Set<string>();
    for (const tx of dashboard.transactions) {
      seen.add(tx.category);
    }
    return Array.from(seen).sort((a, b) => a.localeCompare(b, "pt-BR"));
  }, [dashboard]);

  const visibleTransactions = useMemo(() => {
    if (!dashboard) {
      return [];
    }
    if (selectedCategory === ALL_CATEGORIES_FILTER) {
      return dashboard.transactions;
    }
    return dashboard.transactions.filter(
      (tx) => tx.category === selectedCategory,
    );
  }, [dashboard, selectedCategory]);

  const topCategory = dashboard?.categories[0] ?? null;

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-col gap-4 px-4 py-6 sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
          <div>
            <div className="flex items-center gap-2.5">
              <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-violet-700 text-sm font-bold text-white">
                R$
              </span>
              <h1 className="text-2xl font-bold tracking-tight text-slate-900">
                Organizador de Gastos
              </h1>
            </div>
            <p className="mt-1 text-sm text-slate-600">
              Categorização híbrida e análise mensal de extratos bancários em
              CSV
            </p>
          </div>

          {availableMonths.length > 0 && (
            <div className="flex items-center gap-3">
              <label
                htmlFor="month-selector"
                className="text-sm font-medium text-slate-700"
              >
                Mês de referência:
              </label>
              <select
                id="month-selector"
                value={selectedMonthKey}
                onChange={(event) => handleMonthSelection(event.target.value)}
                className="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm font-semibold text-slate-900 shadow-xs focus:border-violet-600 focus:outline-none"
              >
                {[...availableMonths].reverse().map((item) => (
                  <option key={item.month_label} value={item.month_label}>
                    {item.display_label}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
        <CsvUploadPanel
          isUploading={isUploading}
          lastImportResult={lastImportResult}
          errorMessage={errorMessage}
          onUploadFiles={handleUploadFiles}
          isRecategorizing={isRecategorizing}
          lastRecategorizeResult={lastRecategorizeResult}
          onRecategorize={handleRecategorize}
        />

        {availableMonths.length === 0 && !isLoadingDashboard && (
          <section className="rounded-2xl border border-slate-200 bg-white p-12 text-center shadow-sm">
            <h2 className="text-lg font-semibold text-slate-900">
              Nenhum extrato importado ainda
            </h2>
            <p className="mx-auto mt-2 max-w-lg text-sm text-slate-600">
              Envie um ou mais arquivos CSV de extrato do Nubank no painel acima
              para categorizar suas transações e visualizar os gráficos do mês.
            </p>
          </section>
        )}

        {isLoadingDashboard && (
          <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center text-sm font-medium text-slate-600 shadow-sm">
            Carregando painel mensal...
          </div>
        )}

        {dashboard && !isLoadingDashboard && (
          <>
            <section className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <p className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
                  Gasto líquido ({dashboard.display_label})
                </p>
                <p className="mt-2 text-2xl font-bold text-slate-900">
                  {dashboard.formatted_total_net_expense}
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Descontando estornos e reembolsos por categoria
                </p>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <p className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
                  Maior categoria no mês
                </p>
                <p className="mt-2 text-2xl font-bold text-slate-900">
                  {topCategory ? topCategory.category : "—"}
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  {topCategory
                    ? `${topCategory.formatted_net_expense} (${topCategory.percentage_label})`
                    : "Sem gastos líquidos no período"}
                </p>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <p className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
                  Movimentações no mês
                </p>
                <p className="mt-2 text-2xl font-bold text-slate-900">
                  {dashboard.transactions.length}
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Distribuídas em {dashboard.categories.length} categoria(s) com
                  gasto líquido
                </p>
              </div>
            </section>

            <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                <PlotlyChart figure={dashboard.bar_chart} heightPx={390} />
              </div>
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                <PlotlyChart figure={dashboard.donut_chart} heightPx={390} />
              </div>
            </section>

            {dashboard.categories.length > 0 && (
              <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <h2 className="text-base font-semibold text-slate-900">
                  Resumo por categoria — {dashboard.display_label}
                </h2>
                <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  {dashboard.categories.map((item) => (
                    <button
                      key={item.category}
                      type="button"
                      onClick={() =>
                        setSelectedCategory((prev) =>
                          prev === item.category
                            ? ALL_CATEGORIES_FILTER
                            : item.category,
                        )
                      }
                      className={`cursor-pointer rounded-xl border p-4 text-left transition ${
                        selectedCategory === item.category
                          ? "border-violet-600 bg-violet-50/70"
                          : "border-slate-200 hover:border-violet-300"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-semibold text-slate-900">
                          {item.category}
                        </span>
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
                          {item.percentage_label}
                        </span>
                      </div>
                      <p className="mt-2 text-lg font-bold text-slate-900">
                        {item.formatted_net_expense}
                      </p>
                      <p className="mt-0.5 text-xs text-slate-500">
                        {item.transaction_count} transação(ões)
                      </p>
                    </button>
                  ))}
                </div>
              </section>
            )}

            <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <h2 className="text-base font-semibold text-slate-900">
                  Transações de {dashboard.display_label} (
                  {visibleTransactions.length})
                </h2>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setSelectedCategory(ALL_CATEGORIES_FILTER)}
                    className={`cursor-pointer rounded-full px-3 py-1 text-xs font-semibold transition ${
                      selectedCategory === ALL_CATEGORIES_FILTER
                        ? "bg-violet-700 text-white"
                        : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                    }`}
                  >
                    Todas
                  </button>
                  {transactionCategories.map((category) => (
                    <button
                      key={category}
                      type="button"
                      onClick={() => setSelectedCategory(category)}
                      className={`cursor-pointer rounded-full px-3 py-1 text-xs font-semibold transition ${
                        selectedCategory === category
                          ? "bg-violet-700 text-white"
                          : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                      }`}
                    >
                      {category}
                    </button>
                  ))}
                </div>
              </div>

              <div className="mt-4 overflow-x-auto">
                <table className="w-full border-collapse text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-xs font-semibold tracking-wide text-slate-500 uppercase">
                      <th className="py-3 pr-4">Data</th>
                      <th className="py-3 pr-4">Descrição</th>
                      <th className="py-3 pr-4">Categoria</th>
                      <th className="py-3 text-right">Valor</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {visibleTransactions.map((tx) => (
                      <tr key={tx.identifier} className="hover:bg-slate-50/80">
                        <td className="py-3 pr-4 whitespace-nowrap text-slate-600">
                          {tx.formatted_date}
                        </td>
                        <td className="py-3 pr-4 font-medium text-slate-900">
                          {tx.description}
                        </td>
                        <td className="py-3 pr-4 whitespace-nowrap">
                          <span className="inline-flex rounded-full bg-violet-50 px-2.5 py-0.5 text-xs font-medium text-violet-800">
                            {tx.category}
                          </span>
                        </td>
                        <td
                          className={`py-3 text-right font-semibold whitespace-nowrap ${
                            tx.value_in_cents < 0
                              ? "text-rose-700"
                              : "text-emerald-700"
                          }`}
                        >
                          {tx.formatted_value}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}
      </main>
    </div>
  );
}
