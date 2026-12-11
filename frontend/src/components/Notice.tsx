// Aviso de resultado (importação, reclassificação) ou erro, com botão de fechar.

interface NoticeProps {
  tone: "success" | "error";
  message: string;
  onDismiss: () => void;
}

export function Notice({ tone, message, onDismiss }: NoticeProps) {
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`flex items-start justify-between gap-3 rounded-2xl px-4 py-3 text-sm ${
        tone === "error"
          ? "bg-[#f8e7e2] text-alert"
          : "bg-[#dfefe7] text-income"
      }`}
    >
      <p className="font-medium">{message}</p>
      <button
        type="button"
        onClick={onDismiss}
        className="-m-1 shrink-0 cursor-pointer rounded-full p-1 opacity-80 hover:opacity-100"
      >
        <svg aria-hidden="true" viewBox="0 0 16 16" className="size-4">
          <path
            d="m4 4 8 8M12 4l-8 8"
            stroke="currentColor"
            strokeWidth="1.75"
            strokeLinecap="round"
          />
        </svg>
        <span className="sr-only">Fechar aviso</span>
      </button>
    </div>
  );
}
