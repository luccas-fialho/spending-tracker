// Formatação de valores e datas para exibição (centavos inteiros, sem float).

const MONTH_NAMES = [
  "janeiro",
  "fevereiro",
  "março",
  "abril",
  "maio",
  "junho",
  "julho",
  "agosto",
  "setembro",
  "outubro",
  "novembro",
  "dezembro",
];

const WEEKDAY_NAMES = [
  "domingo",
  "segunda",
  "terça",
  "quarta",
  "quinta",
  "sexta",
  "sábado",
];

/** Formata centavos inteiros como "R$ 1.234,56", sem passar por float. */
export function formatCents(cents: number): string {
  const absolute = Math.abs(Math.trunc(cents));
  const reais = Math.trunc(absolute / 100);
  const centavos = absolute % 100;
  const reaisText = String(reais).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `R$ ${reaisText},${String(centavos).padStart(2, "0")}`;
}

/** Valor com sinal explícito: "+R$ 10,00" para entradas e "−R$ 10,00" para saídas. */
export function formatSignedCents(cents: number): string {
  if (cents === 0) {
    return formatCents(0);
  }
  return `${cents > 0 ? "+" : "−"}${formatCents(cents)}`;
}

/** Separa reais e centavos para a tipografia do valor principal. */
export function splitCents(cents: number): { reais: string; centavos: string } {
  const [reais, centavos] = formatCents(cents).replace("R$ ", "").split(",");
  return { reais, centavos };
}

export function monthName(month: number): string {
  return MONTH_NAMES[month - 1] ?? "";
}

export function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** "2025-12-31" -> { day: "31 de dezembro", weekday: "quarta" } */
export function describeIsoDate(isoDate: string): {
  day: string;
  weekday: string;
} {
  const [year, month, day] = isoDate.split("-").map(Number);
  const date = new Date(year, month - 1, day);
  return {
    day: `${day} de ${monthName(month)}`,
    weekday: WEEKDAY_NAMES[date.getDay()],
  };
}

/** Participação em centésimos de % (0–10000) como "83%" ou "4,5%". */
export function formatShare(basisPoints: number): string {
  if (basisPoints >= 1000) {
    return `${Math.round(basisPoints / 100)}%`;
  }
  const tenths = Math.round(basisPoints / 10);
  return `${Math.trunc(tenths / 10)},${tenths % 10}%`;
}
