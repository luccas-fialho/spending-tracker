// Cliente HTTP para comunicação com o backend FastAPI.

import type {
  AvailableMonthItem,
  ImportCsvResponse,
  MonthlyDashboardResponse,
  RecategorizeResponse,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

async function parseApiError(response: Response): Promise<string> {
  try {
    const payload = (await response.json()) as { detail?: unknown };
    if (typeof payload.detail === "string" && payload.detail.trim() !== "") {
      return payload.detail;
    }
  } catch {
    // Mantém mensagem padrão caso o corpo não seja JSON válido.
  }
  return `Falha na comunicação com a API (HTTP ${response.status}).`;
}

export async function fetchAvailableMonths(): Promise<AvailableMonthItem[]> {
  const response = await fetch(`${API_BASE}/api/months`);
  if (!response.ok) {
    throw new Error(await parseApiError(response));
  }
  return (await response.json()) as AvailableMonthItem[];
}

export async function fetchMonthlyDashboard(
  year: number,
  month: number,
): Promise<MonthlyDashboardResponse> {
  const response = await fetch(`${API_BASE}/api/months/${year}/${month}`);
  if (!response.ok) {
    throw new Error(await parseApiError(response));
  }
  return (await response.json()) as MonthlyDashboardResponse;
}

export async function recategorizeTransactions(): Promise<RecategorizeResponse> {
  const response = await fetch(`${API_BASE}/api/transactions/recategorize`, {
    method: "POST",
  });
  if (!response.ok) {
    throw new Error(await parseApiError(response));
  }
  return (await response.json()) as RecategorizeResponse;
}

export async function uploadNubankCsvFiles(
  files: File[],
): Promise<ImportCsvResponse> {
  const formData = new FormData();
  for (const file of files) {
    formData.append("files", file);
  }

  const response = await fetch(`${API_BASE}/api/transactions/import`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    throw new Error(await parseApiError(response));
  }
  return (await response.json()) as ImportCsvResponse;
}
