// Resumo do mês: quanto foi gasto, comparação com o mês anterior, entradas e
// saídas da conta e o ritmo dos gastos ao longo dos dias.

import { capitalize, monthName, splitCents } from "../lib/format";
import type { MonthlyDashboardResponse } from "../types/api";
import { PlotlyChart } from "./PlotlyChart";

interface SpendingSummaryProps {
  dashboard: MonthlyDashboardResponse;
}

function ComparisonLine({ dashboard }: SpendingSummaryProps) {
  const comparison = dashboard.comparison;
  if (!comparison) {
    return (
      <p className="text-sm text-ink-soft">
        Não há extrato do mês anterior para comparar.
      </p>
    );
  }

  const previousMonth = monthName(dashboard.month === 1 ? 12 : dashboard.month - 1);
  const difference = comparison.difference_in_cents;

  if (difference === 0) {
    return (
      <p className="text-sm text-ink-soft">
        O mesmo valor gasto em {previousMonth}.
      </p>
    );
  }

  const spentMore = difference > 0;
  return (
    <p
      className={`flex items-center gap-1.5 text-sm font-medium ${
        spentMore ? "text-alert" : "text-income"
      }`}
    >
      <svg
        aria-hidden="true"
        viewBox="0 0 16 16"
        className={`size-4 shrink-0 ${spentMore ? "" : "rotate-180"}`}
      >
        <path
          d="M8 13V3M8 3 3.5 7.5M8 3l4.5 4.5"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.75"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <span>
        {comparison.formatted_difference} {spentMore ? "a mais" : "a menos"} que
        em {previousMonth}
      </span>
    </p>
  );
}

function FlowItem({
  label,
  value,
  tone = "text-ink",
}: {
  label: string;
  value: string;
  tone?: string;
}) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-ink-soft">{label}</dt>
      <dd className={`tabular mt-0.5 truncate text-[15px] font-semibold ${tone}`}>
        {value}
      </dd>
    </div>
  );
}

export function SpendingSummary({ dashboard }: SpendingSummaryProps) {
  const { reais, centavos } = splitCents(dashboard.total_net_expense_in_cents);
  const currentMonth = monthName(dashboard.month);
  const previousMonth = monthName(dashboard.month === 1 ? 12 : dashboard.month - 1);
  const balance = dashboard.balance_in_cents;

  return (
    <section
      aria-labelledby="summary-title"
      className="rounded-3xl border border-line bg-surface px-5 pt-5 pb-4 sm:px-6"
    >
      <h2 id="summary-title" className="text-sm font-medium text-ink-soft">
        Gastos em {currentMonth}
      </h2>

      <p className="mt-1 flex items-start font-semibold tracking-tight text-ink">
        <span className="mt-2 mr-1.5 text-lg text-ink-soft">R$</span>
        <span className="tabular text-5xl leading-none sm:text-6xl">{reais}</span>
        <span className="tabular mt-1 text-2xl leading-none text-ink-soft">
          ,{centavos}
        </span>
      </p>

      <div className="mt-3">
        <ComparisonLine dashboard={dashboard} />
      </div>

      <figure className="mt-5">
        <figcaption className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-soft">
          <span>Gasto acumulado dia a dia</span>
          <span className="flex items-center gap-3">
            <span className="flex items-center gap-1.5">
              <span aria-hidden="true" className="h-0.5 w-4 rounded-full bg-spend" />
              {capitalize(currentMonth)}
            </span>
            {dashboard.comparison && (
              <span className="flex items-center gap-1.5">
                <span aria-hidden="true" className="h-0.5 w-4 rounded-full bg-compare" />
                {capitalize(previousMonth)}
              </span>
            )}
          </span>
        </figcaption>
        <div className="-mx-1 mt-1">
          <PlotlyChart
            figure={dashboard.pace_chart}
            heightPx={190}
            ariaLabel={`Gráfico do gasto acumulado em ${currentMonth}${
              dashboard.comparison ? `, comparado com ${previousMonth}` : ""
            }, terminando em ${dashboard.formatted_total_net_expense}.`}
          />
        </div>
      </figure>

      <dl className="mt-3 grid grid-cols-3 gap-3 border-t border-line pt-4">
        <FlowItem
          label="Entrou na conta"
          value={dashboard.formatted_total_inflow}
          tone="text-income"
        />
        <FlowItem label="Saiu da conta" value={dashboard.formatted_total_outflow} />
        <FlowItem
          label={balance >= 0 ? "Sobrou" : "Faltou"}
          value={dashboard.formatted_balance.replace("-", "")}
          tone={balance >= 0 ? "text-income" : "text-alert"}
        />
      </dl>
      <p className="mt-3 text-xs leading-relaxed text-ink-soft">
        Os gastos não contam transferências entre pessoas nem o que voltou como
        estorno, por isso podem ser diferentes do que saiu da conta.
      </p>
    </section>
  );
}
