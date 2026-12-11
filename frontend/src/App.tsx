// Painel do Organizador de Gastos: mês selecionado, resumo, categorias e
// movimentações. Mobile-first: uma coluna no celular, duas no desktop.

import { useCallback, useEffect, useState } from "react";
import { CategoryBreakdown } from "./components/CategoryBreakdown";
import { ImportButton, ImportDropZone } from "./components/ImportControls";
import { MonthTabs } from "./components/MonthTabs";
import { Notice } from "./components/Notice";
import { SpendingSummary } from "./components/SpendingSummary";
import { TransactionList } from "./components/TransactionList";
import {
  fetchAvailableMonths,
  fetchMonthlyDashboard,
  recategorizeTransactions,
  uploadNubankCsvFiles,
} from "./services/apiClient";
import type { AvailableMonthItem, MonthlyDashboardResponse } from "./types/api";

interface NoticeState {
  tone: "success" | "error";
  message: string;
}

function errorText(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback;
}

function prefersReducedMotion(): boolean {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function App() {
  const [availableMonths, setAvailableMonths] = useState<AvailableMonthItem[]>(
    [],
  );
  const [selectedMonthKey, setSelectedMonthKey] = useState<string>("");
  const [dashboard, setDashboard] = useState<MonthlyDashboardResponse | null>(
    null,
  );
  const [selectedCategory, setSelectedCategory] = useState<string | null>(null);
  const [hasLoadedMonths, setHasLoadedMonths] = useState(false);
  const [isLoadingDashboard, setIsLoadingDashboard] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isRecategorizing, setIsRecategorizing] = useState(false);
  const [notice, setNotice] = useState<NoticeState | null>(null);

  const loadMonthData = useCallback(async (year: number, month: number) => {
    setIsLoadingDashboard(true);
    try {
      const data = await fetchMonthlyDashboard(year, month);
      setDashboard(data);
      setSelectedCategory(null);
    } catch (error) {
      setNotice({
        tone: "error",
        message: errorText(error, "Não foi possível carregar o mês escolhido."),
      });
    } finally {
      setIsLoadingDashboard(false);
    }
  }, []);

  const showMonths = useCallback(
    async (months: AvailableMonthItem[], preferredKey?: string) => {
      setAvailableMonths(months);
      if (months.length === 0) {
        return;
      }
      const target =
        months.find((item) => item.month_label === preferredKey) ??
        months[months.length - 1];
      setSelectedMonthKey(target.month_label);
      await loadMonthData(target.year, target.month);
    },
    [loadMonthData],
  );

  useEffect(() => {
    let active = true;
    const initialize = async () => {
      try {
        const months = await fetchAvailableMonths();
        if (active) {
          await showMonths(months);
        }
      } catch (error) {
        if (active) {
          setNotice({
            tone: "error",
            message: errorText(
              error,
              "Não foi possível conectar à API. Verifique se o backend está rodando.",
            ),
          });
        }
      } finally {
        if (active) {
          setHasLoadedMonths(true);
        }
      }
    };
    void initialize();
    return () => {
      active = false;
    };
  }, [showMonths]);

  const handleMonthSelection = (monthKey: string) => {
    if (monthKey === selectedMonthKey) {
      return;
    }
    setSelectedMonthKey(monthKey);
    const target = availableMonths.find((item) => item.month_label === monthKey);
    if (target) {
      void loadMonthData(target.year, target.month);
    }
  };

  const handleUploadFiles = async (files: File[]) => {
    setIsUploading(true);
    setNotice(null);
    try {
      const result = await uploadNubankCsvFiles(files);
      const fileWord = result.files_processed === 1 ? "arquivo" : "arquivos";
      const newWord =
        result.new_records_saved === 1 ? "transação nova" : "transações novas";
      setNotice({
        tone: "success",
        message: `${result.files_processed} ${fileWord} importado(s): ${result.new_records_saved} ${newWord}.`,
      });
      await showMonths(result.available_months, selectedMonthKey);
    } catch (error) {
      setNotice({
        tone: "error",
        message: errorText(error, "Não foi possível importar os arquivos CSV."),
      });
    } finally {
      setIsUploading(false);
    }
  };

  const handleRecategorize = async () => {
    setIsRecategorizing(true);
    setNotice(null);
    try {
      const result = await recategorizeTransactions();
      setNotice({
        tone: "success",
        message: `Categorias atualizadas: ${result.changed_transactions} de ${result.total_transactions} transações mudaram.`,
      });
      const current = availableMonths.find(
        (item) => item.month_label === selectedMonthKey,
      );
      if (current) {
        await loadMonthData(current.year, current.month);
      }
    } catch (error) {
      setNotice({
        tone: "error",
        message: errorText(error, "Não foi possível atualizar as categorias."),
      });
    } finally {
      setIsRecategorizing(false);
    }
  };

  const handleSelectCategory = (category: string) => {
    const next = selectedCategory === category ? null : category;
    setSelectedCategory(next);
    // No celular a lista fica abaixo: leva a pessoa até ela.
    if (next && window.matchMedia("(max-width: 1023px)").matches) {
      document.getElementById("movimentacoes")?.scrollIntoView({
        behavior: prefersReducedMotion() ? "auto" : "smooth",
        block: "start",
      });
    }
  };

  const isBusy = isUploading || isRecategorizing;
  const hasData = availableMonths.length > 0;

  return (
    <div className="min-h-dvh pb-[env(safe-area-inset-bottom)]">
      <header className="sticky top-0 z-10 border-b border-line bg-paper/90 backdrop-blur">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="flex h-14 items-center justify-between gap-3">
            <h1 className="text-[15px] font-semibold text-ink">
              Organizador de Gastos
            </h1>
            {hasData && (
              <ImportButton isBusy={isUploading} onFiles={handleUploadFiles} />
            )}
          </div>
          {hasData && (
            <MonthTabs
              months={availableMonths}
              selectedKey={selectedMonthKey}
              onSelect={handleMonthSelection}
            />
          )}
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-4 px-4 py-4 sm:px-6 sm:py-6">
        {notice && (
          <Notice
            tone={notice.tone}
            message={notice.message}
            onDismiss={() => setNotice(null)}
          />
        )}

        {hasLoadedMonths && !hasData && (
          <div className="mx-auto max-w-xl pt-6">
            <ImportDropZone isBusy={isUploading} onFiles={handleUploadFiles} />
          </div>
        )}

        {!dashboard && hasData && isLoadingDashboard && (
          <p className="py-16 text-center text-sm text-ink-soft">
            Carregando o mês…
          </p>
        )}

        {dashboard && (
          <div
            aria-busy={isLoadingDashboard}
            className={`grid grid-cols-1 gap-4 transition-opacity lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] lg:items-start lg:gap-6 ${
              isLoadingDashboard ? "opacity-60" : ""
            }`}
          >
            <div className="min-w-0 space-y-4">
              <SpendingSummary dashboard={dashboard} />
              <CategoryBreakdown
                categories={dashboard.categories}
                selectedCategory={selectedCategory}
                onSelectCategory={handleSelectCategory}
              />
            </div>
            <TransactionList
              transactions={dashboard.transactions}
              selectedCategory={selectedCategory}
              onClearCategory={() => setSelectedCategory(null)}
            />
          </div>
        )}

        {hasData && (
          <section
            aria-labelledby="settings-title"
            className="flex flex-col gap-3 rounded-3xl border border-line px-5 py-5 sm:flex-row sm:items-center sm:justify-between sm:px-6"
          >
            <div>
              <h2 id="settings-title" className="text-sm font-semibold text-ink">
                Categorias erradas?
              </h2>
              <p className="mt-1 max-w-prose text-sm text-ink-soft">
                Depois de editar as regras de categorias, aplique de novo a todas
                as transações já importadas.
              </p>
            </div>
            <button
              type="button"
              disabled={isBusy}
              onClick={() => void handleRecategorize()}
              className="shrink-0 cursor-pointer self-start rounded-full bg-surface px-4 py-2 text-sm font-medium text-ink shadow-[0_0_0_1px_var(--color-line)] hover:shadow-[0_0_0_1px_var(--color-ink-soft)] disabled:cursor-wait disabled:opacity-60 sm:self-auto"
            >
              {isRecategorizing ? "Atualizando…" : "Atualizar categorias"}
            </button>
          </section>
        )}
      </main>
    </div>
  );
}
