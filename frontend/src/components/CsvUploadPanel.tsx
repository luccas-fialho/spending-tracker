// Painel de upload e arraste de um ou múltiplos arquivos CSV do Nubank.

import { type ChangeEvent, type DragEvent, useRef, useState } from "react";
import type { ImportCsvResponse, RecategorizeResponse } from "../types/api";

interface CsvUploadPanelProps {
  isUploading: boolean;
  lastImportResult: ImportCsvResponse | null;
  errorMessage: string | null;
  onUploadFiles: (files: File[]) => Promise<void>;
  isRecategorizing: boolean;
  lastRecategorizeResult: RecategorizeResponse | null;
  onRecategorize: () => Promise<void>;
}

export function CsvUploadPanel({
  isUploading,
  lastImportResult,
  errorMessage,
  onUploadFiles,
  isRecategorizing,
  lastRecategorizeResult,
  onRecategorize,
}: CsvUploadPanelProps) {
  const isBusy = isUploading || isRecategorizing;
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  const handleFileList = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) {
      return;
    }
    const files = Array.from(fileList);
    void onUploadFiles(files);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const handleInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    handleFileList(event.target.files);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    if (!isBusy) {
      handleFileList(event.dataTransfer.files);
    }
  };

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <div
        onDragOver={(event) => {
          event.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        className={`flex flex-col items-center justify-between gap-4 rounded-xl border-2 border-dashed p-5 transition sm:flex-row ${
          isDragging
            ? "border-violet-500 bg-violet-50/70"
            : "border-slate-300 bg-slate-50/60 hover:border-violet-400"
        }`}
      >
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            Importar extratos CSV do Nubank
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Selecione ou arraste um ou mais arquivos{" "}
            <code className="rounded bg-slate-200/70 px-1.5 py-0.5 text-xs">
              .csv
            </code>{" "}
            (duplicatas são ignoradas automaticamente).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={isBusy}
            onClick={() => void onRecategorize()}
            title="Reaplica as regras atuais (e o LLM, se configurado) a todas as transações salvas"
            className="cursor-pointer rounded-xl border border-violet-300 bg-white px-5 py-2.5 text-sm font-semibold text-violet-700 shadow-sm transition hover:bg-violet-50 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isRecategorizing ? "Reclassificando..." : "Reclassificar tudo"}
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".csv,text/csv"
            multiple
            onChange={handleInputChange}
            className="hidden"
          />
          <button
            type="button"
            disabled={isBusy}
            onClick={() => fileInputRef.current?.click()}
            className="cursor-pointer rounded-xl bg-violet-700 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-violet-800 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isUploading ? "Importando..." : "Selecionar CSV(s)"}
          </button>
        </div>
      </div>

      {lastImportResult && (
        <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          <strong>Importação concluída:</strong>{" "}
          {lastImportResult.files_processed} arquivo(s) processado(s),{" "}
          {lastImportResult.transactions_parsed} transação(ões) lida(s) e{" "}
          {lastImportResult.new_records_saved} nova(s) salva(s) (total no banco:{" "}
          {lastImportResult.total_stored_transactions}).
        </div>
      )}

      {lastRecategorizeResult && (
        <div className="mt-4 rounded-xl border border-violet-200 bg-violet-50 px-4 py-3 text-sm text-violet-900">
          <strong>Reclassificação concluída:</strong>{" "}
          {lastRecategorizeResult.changed_transactions} de{" "}
          {lastRecategorizeResult.total_transactions} transação(ões) mudaram de
          categoria.
        </div>
      )}

      {errorMessage && (
        <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900">
          <strong>Erro:</strong> {errorMessage}
        </div>
      )}
    </section>
  );
}
