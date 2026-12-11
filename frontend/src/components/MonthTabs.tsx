// Seletor de mês em abas roláveis (mais recente à direita, já visível).

import { useEffect, useRef } from "react";
import { capitalize, monthName } from "../lib/format";
import type { AvailableMonthItem } from "../types/api";

interface MonthTabsProps {
  months: AvailableMonthItem[];
  selectedKey: string;
  onSelect: (monthKey: string) => void;
}

export function MonthTabs({ months, selectedKey, onSelect }: MonthTabsProps) {
  const listRef = useRef<HTMLDivElement | null>(null);
  const spansYears = new Set(months.map((item) => item.year)).size > 1;

  useEffect(() => {
    const selected = listRef.current?.querySelector<HTMLElement>(
      '[aria-current="true"]',
    );
    selected?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [selectedKey]);

  return (
    <nav aria-label="Mês">
      <div
        ref={listRef}
        className="scrollbar-none -mx-4 flex gap-1.5 overflow-x-auto px-4 pb-3 sm:mx-0 sm:px-0"
      >
        {months.map((item) => {
          const isSelected = item.month_label === selectedKey;
          const label = capitalize(monthName(item.month));
          return (
            <button
              key={item.month_label}
              type="button"
              aria-current={isSelected ? "true" : undefined}
              onClick={() => onSelect(item.month_label)}
              className={`shrink-0 cursor-pointer rounded-full px-4 py-2 text-sm font-medium transition-colors ${
                isSelected
                  ? "bg-ink text-surface"
                  : "bg-surface text-ink-soft shadow-[0_0_0_1px_var(--color-line)] hover:text-ink"
              }`}
            >
              {label}
              {spansYears && (
                <span className={isSelected ? "text-surface/70" : "text-ink-soft"}>
                  {" "}
                  {item.year}
                </span>
              )}
            </button>
          );
        })}
      </div>
    </nav>
  );
}
