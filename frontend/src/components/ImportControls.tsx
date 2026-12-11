// Controles de importação: botão compacto (cabeçalho) e área de arraste (estado
// vazio), ambos abrindo o mesmo seletor de arquivos CSV.

import { type DragEvent, useRef, useState } from "react";

interface ImportButtonProps {
  isBusy: boolean;
  onFiles: (files: File[]) => void;
}

function useCsvPicker(onFiles: (files: File[]) => void) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const input = (
    <input
      ref={inputRef}
      type="file"
      accept=".csv,text/csv"
      multiple
      className="hidden"
      onChange={(event) => {
        const files = Array.from(event.target.files ?? []);
        if (files.length > 0) {
          onFiles(files);
        }
        event.target.value = "";
      }}
    />
  );
  return { input, open: () => inputRef.current?.click() };
}

export function ImportButton({ isBusy, onFiles }: ImportButtonProps) {
  const picker = useCsvPicker(onFiles);
  return (
    <>
      {picker.input}
      <button
        type="button"
        disabled={isBusy}
        onClick={picker.open}
        className="inline-flex cursor-pointer items-center gap-2 rounded-full bg-ink px-4 py-2 text-sm font-medium text-surface transition-opacity hover:opacity-90 disabled:cursor-wait disabled:opacity-60"
      >
        <svg aria-hidden="true" viewBox="0 0 16 16" className="size-4">
          <path
            d="M8 11V2.5M8 2.5 4.5 6M8 2.5 11.5 6M2.5 10.5v2a1 1 0 0 0 1 1h9a1 1 0 0 0 1-1v-2"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
        {isBusy ? "Importando…" : "Importar CSV"}
      </button>
    </>
  );
}

export function ImportDropZone({ isBusy, onFiles }: ImportButtonProps) {
  const picker = useCsvPicker(onFiles);
  const [isDragging, setIsDragging] = useState(false);

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    const files = Array.from(event.dataTransfer.files);
    if (!isBusy && files.length > 0) {
      onFiles(files);
    }
  };

  return (
    <div
      onDragOver={(event) => {
        event.preventDefault();
        setIsDragging(true);
      }}
      onDragLeave={() => setIsDragging(false)}
      onDrop={handleDrop}
      className={`rounded-3xl border-2 border-dashed px-6 py-10 text-center transition-colors ${
        isDragging ? "border-spend bg-spend-wash" : "border-line bg-surface"
      }`}
    >
      {picker.input}
      <h2 className="text-xl font-semibold text-ink">
        Comece pelo extrato do Nubank
      </h2>
      <p className="mx-auto mt-2 max-w-sm text-sm leading-relaxed text-ink-soft">
        No app do Nubank, exporte o extrato da conta em CSV e envie aqui. Pode
        mandar vários meses de uma vez: transações repetidas são ignoradas.
      </p>
      <button
        type="button"
        disabled={isBusy}
        onClick={picker.open}
        className="mt-6 inline-flex cursor-pointer items-center rounded-full bg-ink px-5 py-3 text-sm font-medium text-surface transition-opacity hover:opacity-90 disabled:cursor-wait disabled:opacity-60"
      >
        {isBusy ? "Importando…" : "Escolher arquivos CSV"}
      </button>
      <p className="mt-3 hidden text-xs text-ink-soft sm:block">
        ou arraste os arquivos para cá
      </p>
    </div>
  );
}
