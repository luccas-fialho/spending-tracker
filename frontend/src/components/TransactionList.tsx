// Movimentações do mês agrupadas por dia, com filtro por direção (entradas ou
// saídas) e pela categoria escolhida no resumo.

import { useMemo, useState } from "react";
import { describeIsoDate, formatSignedCents } from "../lib/format";
import type { TransactionItem } from "../types/api";

type Direction = "all" | "out" | "in";

const DIRECTION_OPTIONS: { value: Direction; label: string }[] = [
  { value: "all", label: "Todas" },
  { value: "out", label: "Saídas" },
  { value: "in", label: "Entradas" },
];

interface TransactionListProps {
  transactions: TransactionItem[];
  selectedCategory: string | null;
  onClearCategory: () => void;
}

interface DayGroup {
  isoDate: string;
  items: TransactionItem[];
}

function groupByDay(transactions: TransactionItem[]): DayGroup[] {
  const groups: DayGroup[] = [];
  for (const tx of transactions) {
    const last = groups[groups.length - 1];
    if (last && last.isoDate === tx.iso_date) {
      last.items.push(tx);
    } else {
      groups.push({ isoDate: tx.iso_date, items: [tx] });
    }
  }
  return groups;
}

function TransactionRow({ tx }: { tx: TransactionItem }) {
  const isIncome = tx.value_in_cents > 0;
  return (
    <li className="flex items-start justify-between gap-4 py-3">
      <div className="min-w-0">
        <p className="truncate text-[15px] font-medium text-ink" title={tx.description}>
          {tx.title}
        </p>
        <p className="mt-0.5 flex flex-wrap gap-x-2 text-xs text-ink-soft">
          {tx.kind_label && <span>{tx.kind_label}</span>}
          <span className="rounded-full bg-paper px-2 py-px text-ink">
            {tx.category}
          </span>
        </p>
      </div>
      <p
        className={`tabular shrink-0 pt-px text-[15px] font-semibold ${
          isIncome ? "text-income" : "text-ink"
        }`}
      >
        {formatSignedCents(tx.value_in_cents)}
      </p>
    </li>
  );
}

export function TransactionList({
  transactions,
  selectedCategory,
  onClearCategory,
}: TransactionListProps) {
  const [direction, setDirection] = useState<Direction>("all");

  const visible = useMemo(
    () =>
      transactions.filter((tx) => {
        if (selectedCategory && tx.category !== selectedCategory) {
          return false;
        }
        if (direction === "out") {
          return tx.value_in_cents < 0;
        }
        if (direction === "in") {
          return tx.value_in_cents > 0;
        }
        return true;
      }),
    [transactions, selectedCategory, direction],
  );

  const groups = useMemo(() => groupByDay(visible), [visible]);

  return (
    <section
      id="movimentacoes"
      aria-labelledby="transactions-title"
      className="scroll-mt-32 rounded-3xl border border-line bg-surface px-5 py-5 sm:px-6"
    >
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="transactions-title" className="text-lg font-semibold text-ink">
          Movimentações
        </h2>
        <span className="tabular text-sm text-ink-soft">
          {visible.length} de {transactions.length}
        </span>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <div
          role="group"
          aria-label="Filtrar por direção"
          className="inline-flex rounded-full bg-paper p-1"
        >
          {DIRECTION_OPTIONS.map((option) => (
            <button
              key={option.value}
              type="button"
              aria-pressed={direction === option.value}
              onClick={() => setDirection(option.value)}
              className={`cursor-pointer rounded-full px-3.5 py-1.5 text-sm font-medium transition-colors ${
                direction === option.value
                  ? "bg-surface text-ink shadow-[0_0_0_1px_var(--color-line)]"
                  : "text-ink-soft hover:text-ink"
              }`}
            >
              {option.label}
            </button>
          ))}
        </div>

        {selectedCategory && (
          <button
            type="button"
            onClick={onClearCategory}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-spend-wash py-1.5 pr-2.5 pl-3.5 text-sm font-medium text-spend"
          >
            {selectedCategory}
            <svg aria-hidden="true" viewBox="0 0 16 16" className="size-3.5">
              <path
                d="m4 4 8 8M12 4l-8 8"
                stroke="currentColor"
                strokeWidth="1.75"
                strokeLinecap="round"
              />
            </svg>
            <span className="sr-only">(remover filtro de categoria)</span>
          </button>
        )}
      </div>

      {groups.length === 0 ? (
        <p className="mt-6 text-sm text-ink-soft">
          Nenhuma movimentação com esses filtros.
        </p>
      ) : (
        <div className="mt-2">
          {groups.map((group) => {
            const { day, weekday } = describeIsoDate(group.isoDate);
            return (
              <div key={group.isoDate}>
                <h3 className="sticky top-[6.6rem] z-[1] -mx-1 flex items-baseline gap-2 bg-surface/95 px-1 pt-4 pb-1 backdrop-blur">
                  <span className="text-sm font-semibold text-ink">{day}</span>
                  <span className="text-xs text-ink-soft">{weekday}</span>
                </h3>
                <ul className="divide-y divide-line">
                  {group.items.map((tx) => (
                    <TransactionRow key={tx.identifier} tx={tx} />
                  ))}
                </ul>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
