// "Para onde foi o dinheiro": categorias em barras horizontais ordenadas, uma
// só cor. Tocar em uma categoria filtra a lista de movimentações.

import { formatShare } from "../lib/format";
import type { CategoryExpenseItem } from "../types/api";

interface CategoryBreakdownProps {
  categories: CategoryExpenseItem[];
  selectedCategory: string | null;
  onSelectCategory: (category: string) => void;
}

function Highlight({ top }: { top: CategoryExpenseItem }) {
  // Só vale destacar quando uma categoria domina o mês.
  if (top.share_basis_points < 4000) {
    return null;
  }
  return (
    <p className="mt-1 text-sm text-ink-soft">
      {top.category} levou {formatShare(top.share_basis_points)} dos gastos do mês.
    </p>
  );
}

export function CategoryBreakdown({
  categories,
  selectedCategory,
  onSelectCategory,
}: CategoryBreakdownProps) {
  if (categories.length === 0) {
    return null;
  }

  const largest = categories[0].net_expense_in_cents;

  return (
    <section
      aria-labelledby="categories-title"
      className="rounded-3xl border border-line bg-surface px-5 py-5 sm:px-6"
    >
      <h2 id="categories-title" className="text-lg font-semibold text-ink">
        Para onde foi o dinheiro
      </h2>
      <Highlight top={categories[0]} />

      <ul className="mt-4 -mx-2 space-y-1">
        {categories.map((item) => {
          const isSelected = selectedCategory === item.category;
          // Largura relativa à maior categoria (só para desenhar a barra).
          const widthPercent = Math.max(
            2,
            Math.round((item.net_expense_in_cents * 100) / largest),
          );
          return (
            <li key={item.category}>
              <button
                type="button"
                aria-pressed={isSelected}
                onClick={() => onSelectCategory(item.category)}
                className={`w-full cursor-pointer rounded-xl px-2 py-2.5 text-left transition-colors ${
                  isSelected ? "bg-spend-wash" : "hover:bg-paper"
                }`}
              >
                <span className="flex items-baseline justify-between gap-3">
                  <span className="truncate text-[15px] font-medium text-ink">
                    {item.category}
                  </span>
                  <span className="tabular shrink-0 text-[15px] font-semibold text-ink">
                    {item.formatted_net_expense}
                  </span>
                </span>
                <span className="mt-2 flex items-center gap-3">
                  <span
                    aria-hidden="true"
                    className="h-1.5 flex-1 overflow-hidden rounded-full bg-spend-wash"
                  >
                    <span
                      className="block h-full rounded-full bg-spend"
                      style={{ width: `${widthPercent}%` }}
                    />
                  </span>
                  <span className="tabular w-10 shrink-0 text-right text-xs font-medium text-ink">
                    {formatShare(item.share_basis_points)}
                    <span className="sr-only"> do total</span>
                  </span>
                  <span className="tabular w-14 shrink-0 text-right text-xs text-ink-soft">
                    {item.transaction_count}{" "}
                    {item.transaction_count === 1 ? "item" : "itens"}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      <p className="mt-3 text-xs text-ink-soft">
        Escolha uma categoria para ver só as movimentações dela.
      </p>
    </section>
  );
}
