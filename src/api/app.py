"""Aplicação FastAPI que expõe ingestão CSV, categorização híbrida e painel mensal."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd

from src.analytics.monthly import (
    aggregate_monthly_expenses_by_category,
    compute_daily_cumulative_expense,
    compute_monthly_cash_flow,
    extract_available_months,
    filter_transactions_by_month,
    previous_year_month,
    validate_year_month,
)
from src.api.schemas import (
    AvailableMonthItem,
    CategoryExpenseItem,
    HealthResponse,
    ImportCsvResponse,
    MonthComparison,
    MonthlyDashboardResponse,
    RecategorizeResponse,
    TransactionItem,
)
from src.categorizer.adapters import (
    create_llm_classifier_from_env,
    resolve_runtime_settings,
)
from src.categorizer.description import describe_for_display
from src.categorizer.hybrid import categorize_transactions
from src.categorizer.llm import LLMClassifier
from src.categorizer.rules import FALLBACK_CATEGORY, load_rules_from_json
from src.charts.monthly import (
    create_monthly_pace_chart,
    format_cents_as_brl,
    format_month_reference,
)
from src.parser.nubank import (
    combine_transactions,
    parse_nubank_dataframe,
    read_raw_nubank_csv_bytes,
)
from src.storage.sqlite import load_transactions, save_transactions

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class AppSettings:
    """Configurações injetáveis da aplicação web."""

    database_path: Path
    rules_path: Path
    llm_provider_name: str = "none"
    llm_classifier: LLMClassifier | None = None


def load_default_settings() -> AppSettings:
    """Carrega configurações padrão combinando ``.env`` e variáveis do ambiente."""
    env_file = PROJECT_ROOT / ".env"
    runtime_env = resolve_runtime_settings(env_file=env_file)

    raw_db = runtime_env.get("DATABASE_PATH", "").strip()
    db_path = Path(raw_db) if raw_db else PROJECT_ROOT / "data" / "transactions.db"
    if not db_path.is_absolute():
        db_path = PROJECT_ROOT / db_path

    raw_rules = runtime_env.get("CATEGORIES_RULES_PATH", "").strip()
    rules_path = (
        Path(raw_rules) if raw_rules else PROJECT_ROOT / "config" / "categories.json"
    )
    if not rules_path.is_absolute():
        rules_path = PROJECT_ROOT / rules_path

    provider_name, classifier = create_llm_classifier_from_env(env_file=env_file)
    return AppSettings(
        database_path=db_path,
        rules_path=rules_path,
        llm_provider_name=provider_name,
        llm_classifier=classifier,
    )


def _build_available_month_items(df: pd.DataFrame) -> list[AvailableMonthItem]:
    """Converte o DataFrame de meses disponíveis em lista tipada para a API."""
    months_df = extract_available_months(df)
    items: list[AvailableMonthItem] = []
    for year, month, label in zip(
        months_df["year"],
        months_df["month"],
        months_df["month_label"],
    ):
        year_int = int(year)
        month_int = int(month)
        items.append(
            AvailableMonthItem(
                year=year_int,
                month=month_int,
                month_label=str(label),
                display_label=format_month_reference(year_int, month_int),
            )
        )
    return items


def _format_percentage_label(part_cents: int, total_cents: int) -> str:
    """Calcula participação percentual usando Decimal (sem float)."""
    if total_cents <= 0:
        return "0,0%"
    percentage = (Decimal(part_cents) * Decimal(100) / Decimal(total_cents)).quantize(
        Decimal("0.1"),
        rounding=ROUND_HALF_UP,
    )
    return f"{str(percentage).replace('.', ',')}%"


def _share_basis_points(part_cents: int, total_cents: int) -> int:
    """Participação em centésimos de ponto percentual (0 a 10000), só inteiros."""
    if total_cents <= 0:
        return 0
    return (part_cents * 10000 + total_cents // 2) // total_cents


def create_app(settings: AppSettings | None = None) -> FastAPI:
    """Cria e configura a instância FastAPI com dependências isoladas."""
    active_settings = settings if settings is not None else load_default_settings()

    api = FastAPI(
        title="Organizador de Gastos API",
        description="API REST para importação de extratos CSV, categorização híbrida e gráficos mensais.",
        version="0.1.0",
    )

    api.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @api.get("/api/health", response_model=HealthResponse)
    def get_health() -> HealthResponse:
        """Verifica disponibilidade da API e qual modo de LLM está configurado."""
        return HealthResponse(
            status="ok",
            llm_provider=active_settings.llm_provider_name,
        )

    @api.get("/api/months", response_model=list[AvailableMonthItem])
    def list_months() -> list[AvailableMonthItem]:
        """Lista todos os meses que possuem transações armazenadas."""
        stored_df = load_transactions(active_settings.database_path)
        return _build_available_month_items(stored_df)

    @api.post("/api/transactions/import", response_model=ImportCsvResponse)
    async def import_csv_files(
        files: list[UploadFile] = File(...),
    ) -> ImportCsvResponse:
        """Recebe um ou mais arquivos CSV do Nubank, deduplica, categoriza e salva."""
        if not files:
            raise HTTPException(
                status_code=400,
                detail="Envie ao menos um arquivo CSV para importação.",
            )

        parsed_frames: list[pd.DataFrame] = []
        for uploaded in files:
            filename = uploaded.filename or "extrato.csv"
            content = await uploaded.read()
            try:
                raw_df = read_raw_nubank_csv_bytes(content, source_name=filename)
                parsed_df = parse_nubank_dataframe(raw_df)
            except (ValueError, TypeError) as exc:
                raise HTTPException(
                    status_code=400,
                    detail=f"Erro ao processar '{filename}': {exc}",
                ) from exc
            parsed_frames.append(parsed_df)

        combined_upload = combine_transactions(parsed_frames)
        new_records = save_transactions(combined_upload, active_settings.database_path)

        rules = load_rules_from_json(active_settings.rules_path)
        stored_df = load_transactions(active_settings.database_path)
        categorized_df = categorize_transactions(
            stored_df,
            rules,
            llm_classifier=active_settings.llm_classifier,
        )
        save_transactions(categorized_df, active_settings.database_path)

        final_df = load_transactions(active_settings.database_path)
        return ImportCsvResponse(
            files_processed=len(files),
            transactions_parsed=len(combined_upload),
            new_records_saved=new_records,
            total_stored_transactions=len(final_df),
            available_months=_build_available_month_items(final_df),
        )

    @api.post(
        "/api/transactions/recategorize",
        response_model=RecategorizeResponse,
    )
    def recategorize_stored_transactions() -> RecategorizeResponse:
        """Reaplica regras atuais e LLM a todas as transações já salvas."""
        rules = load_rules_from_json(active_settings.rules_path)
        stored_df = load_transactions(active_settings.database_path)
        if stored_df.empty:
            return RecategorizeResponse(total_transactions=0, changed_transactions=0)

        recategorized_df = categorize_transactions(
            stored_df,
            rules,
            llm_classifier=active_settings.llm_classifier,
            overwrite_existing=True,
        )
        previous = dict(zip(stored_df["identifier"], stored_df["category"]))
        changed = sum(
            1
            for identifier, category in zip(
                recategorized_df["identifier"],
                recategorized_df["category"],
            )
            if previous.get(identifier) != category
        )
        save_transactions(
            recategorized_df,
            active_settings.database_path,
            overwrite_categories=True,
        )
        return RecategorizeResponse(
            total_transactions=len(recategorized_df),
            changed_transactions=changed,
        )

    @api.get("/api/months/{year}/{month}", response_model=MonthlyDashboardResponse)
    def get_monthly_dashboard(year: int, month: int) -> MonthlyDashboardResponse:
        """Retorna resumo por categoria, transações e figuras Plotly do mês."""
        try:
            validate_year_month(year, month)
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        stored_df = load_transactions(active_settings.database_path)
        month_transactions_df = filter_transactions_by_month(stored_df, year, month)
        summary_df = aggregate_monthly_expenses_by_category(stored_df, year, month)

        total_cents = (
            int(summary_df["net_expense_in_cents"].sum())
            if not summary_df.empty
            else 0
        )

        category_items = [
            CategoryExpenseItem(
                category=str(cat),
                net_expense_in_cents=int(cents),
                formatted_net_expense=format_cents_as_brl(int(cents)),
                transaction_count=int(count),
                percentage_label=_format_percentage_label(int(cents), total_cents),
                share_basis_points=_share_basis_points(int(cents), total_cents),
            )
            for cat, cents, count in zip(
                summary_df["category"],
                summary_df["net_expense_in_cents"],
                summary_df["transaction_count"],
            )
        ]

        sorted_tx = (
            month_transactions_df.iloc[::-1].reset_index(drop=True)
            if not month_transactions_df.empty
            else month_transactions_df
        )

        transaction_items = [
            TransactionItem(
                identifier=str(identifier),
                iso_date=tx_date.strftime("%Y-%m-%d"),
                formatted_date=tx_date.strftime("%d/%m/%Y"),
                value_in_cents=int(cents),
                formatted_value=format_cents_as_brl(int(cents)),
                description=str(description),
                title=display.title,
                kind_label=display.kind_label,
                category=str(category).strip() or FALLBACK_CATEGORY,
            )
            for identifier, tx_date, cents, description, category, display in zip(
                sorted_tx["identifier"],
                sorted_tx["transaction_date"],
                sorted_tx["value_in_cents"],
                sorted_tx["description"],
                sorted_tx["category"],
                [describe_for_display(str(d)) for d in sorted_tx["description"]],
            )
        ]

        inflow_cents, outflow_cents = compute_monthly_cash_flow(stored_df, year, month)
        balance_cents = inflow_cents - outflow_cents

        prev_year, prev_month = previous_year_month(year, month)
        previous_summary = aggregate_monthly_expenses_by_category(
            stored_df, year=prev_year, month=prev_month
        )
        previous_has_data = not filter_transactions_by_month(
            stored_df, prev_year, prev_month
        ).empty
        comparison: MonthComparison | None = None
        if previous_has_data:
            previous_total = int(previous_summary["net_expense_in_cents"].sum())
            difference = total_cents - previous_total
            comparison = MonthComparison(
                display_label=format_month_reference(prev_year, prev_month),
                total_net_expense_in_cents=previous_total,
                formatted_total_net_expense=format_cents_as_brl(previous_total),
                difference_in_cents=difference,
                formatted_difference=format_cents_as_brl(abs(difference)),
            )

        pace_fig = create_monthly_pace_chart(
            compute_daily_cumulative_expense(stored_df, year, month),
            year=year,
            month=month,
            previous_df=(
                compute_daily_cumulative_expense(stored_df, prev_year, prev_month)
                if previous_has_data
                else None
            ),
        )

        return MonthlyDashboardResponse(
            year=year,
            month=month,
            month_label=f"{year:04d}-{month:02d}",
            display_label=format_month_reference(year, month),
            total_net_expense_in_cents=total_cents,
            formatted_total_net_expense=format_cents_as_brl(total_cents),
            total_inflow_in_cents=inflow_cents,
            formatted_total_inflow=format_cents_as_brl(inflow_cents),
            total_outflow_in_cents=outflow_cents,
            formatted_total_outflow=format_cents_as_brl(outflow_cents),
            balance_in_cents=balance_cents,
            formatted_balance=format_cents_as_brl(balance_cents),
            comparison=comparison,
            categories=category_items,
            transactions=transaction_items,
            pace_chart=json.loads(pace_fig.to_json()),
        )

    return api


app = create_app()
