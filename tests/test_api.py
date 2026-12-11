"""Testes de integração da API FastAPI usando TestClient."""

from collections.abc import Sequence
from pathlib import Path

from fastapi.testclient import TestClient

from src.api.app import AppSettings, create_app


class FakeApiLLM:
    """Classificador fake para validar integração do endpoint com o contrato LLM."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def classify(
        self,
        description: str,
        categories: Sequence[str],
        *,
        temperature: float = 0.0,
    ) -> str | None:
        self.calls.append(description)
        if "Sorriso" in description:
            return "Saúde"
        return "Outros"


def _create_test_client(
    tmp_path: Path,
    fake_llm: FakeApiLLM | None = None,
) -> TestClient:
    """Cria TestClient apontando para banco SQLite temporário isolado."""
    rules_path = Path(__file__).resolve().parents[1] / "config" / "categories.json"
    settings = AppSettings(
        database_path=tmp_path / "api_test.db",
        rules_path=rules_path,
        llm_provider_name="fake" if fake_llm else "none",
        llm_classifier=fake_llm,
    )
    return TestClient(create_app(settings))


class TestFastApiEndpoints:
    """Testes dos endpoints REST de saúde, importação CSV, meses e painel mensal."""

    def test_health_and_initially_empty_months(self, tmp_path: Path) -> None:
        client = _create_test_client(tmp_path)

        health_resp = client.get("/api/health")
        assert health_resp.status_code == 200
        assert health_resp.json() == {"status": "ok", "llm_provider": "none"}

        months_resp = client.get("/api/months")
        assert months_resp.status_code == 200
        assert months_resp.json() == []

    def test_multi_csv_upload_deduplication_categorization_and_monthly_dashboard(
        self, tmp_path: Path
    ) -> None:
        fake_llm = FakeApiLLM()
        client = _create_test_client(tmp_path, fake_llm=fake_llm)

        csv_1 = (
            "Data,Valor,Identificador,Descrição\n"
            "28/02/2026,-50.00,id-fev-1,Compra no débito - Uber\n"
            "05/03/2026,4500.00,id-mar-sal,Salário Empresa Fictícia\n"
            "10/03/2026,-120.00,id-mar-merc,Supermercado Bairro\n"
        ).encode("utf-8")

        csv_2 = (
            "Data,Valor,Identificador,Descrição\n"
            "10/03/2026,-120.00,id-mar-merc,Supermercado Bairro\n"
            "14/03/2026,20.00,id-mar-estorno,Estorno iFood\n"
            "18/03/2026,-200.00,id-mar-odonto,Consultório Dr. Sorriso\n"
        ).encode("cp1252")

        import_resp = client.post(
            "/api/transactions/import",
            files=[
                ("files", ("parte1.csv", csv_1, "text/csv")),
                ("files", ("parte2.csv", csv_2, "text/csv")),
            ],
        )
        assert import_resp.status_code == 200
        payload = import_resp.json()

        assert payload["files_processed"] == 2
        assert payload["transactions_parsed"] == 5  # 'id-mar-merc' deduplicado
        assert payload["new_records_saved"] == 5
        assert payload["total_stored_transactions"] == 5
        assert [m["month_label"] for m in payload["available_months"]] == [
            "2026-02",
            "2026-03",
        ]

        # Reimportar o mesmo arquivo não duplica nem rechama o LLM
        reimport_resp = client.post(
            "/api/transactions/import",
            files=[("files", ("parte2.csv", csv_2, "text/csv"))],
        )
        assert reimport_resp.status_code == 200
        assert reimport_resp.json()["new_records_saved"] == 0
        assert fake_llm.calls == ["Consultório Dr. Sorriso"]

        # Consulta o painel consolidado de Março/2026
        dashboard_resp = client.get("/api/months/2026/3")
        assert dashboard_resp.status_code == 200
        dashboard = dashboard_resp.json()

        assert dashboard["display_label"] == "Março/2026"
        # Saúde: 20000; Alimentação: -12000 + 2000 = -10000 -> gasto líquido 10000
        # Total gasto líquido: 30000 (R$ 300,00)
        assert dashboard["total_net_expense_in_cents"] == 30000
        assert dashboard["formatted_total_net_expense"] == "R$ 300,00"
        assert [c["category"] for c in dashboard["categories"]] == [
            "Saúde",
            "Alimentação",
        ]
        assert [c["net_expense_in_cents"] for c in dashboard["categories"]] == [
            20000,
            10000,
        ]
        assert [c["percentage_label"] for c in dashboard["categories"]] == [
            "66,7%",
            "33,3%",
        ]
        assert [c["share_basis_points"] for c in dashboard["categories"]] == [
            6667,
            3333,
        ]
        assert len(dashboard["transactions"]) == 4
        # Entradas: 4500 + 20 ; saídas: 120 + 200
        assert dashboard["total_inflow_in_cents"] == 452000
        assert dashboard["total_outflow_in_cents"] == 32000
        assert dashboard["balance_in_cents"] == 420000
        assert dashboard["formatted_balance"] == "R$ 4.200,00"
        # Fevereiro: só o Uber de R$ 50,00
        assert dashboard["comparison"] == {
            "display_label": "Fevereiro/2026",
            "total_net_expense_in_cents": 5000,
            "formatted_total_net_expense": "R$ 50,00",
            "difference_in_cents": 25000,
            "formatted_difference": "R$ 250,00",
        }
        assert [t["name"] for t in dashboard["pace_chart"]["data"]] == [
            "Fevereiro",
            "Março",
        ]
        odonto = next(
            t for t in dashboard["transactions"] if t["identifier"] == "id-mar-odonto"
        )
        assert odonto["title"] == "Consultório Dr. Sorriso"
        assert odonto["kind_label"] == ""

        # Fevereiro não tem mês anterior com dados: sem comparação
        february = client.get("/api/months/2026/2").json()
        assert february["comparison"] is None
        assert february["transactions"][0]["title"] == "Uber"
        assert february["transactions"][0]["kind_label"] == "Compra no débito"

    def test_returns_400_with_portuguese_message_on_invalid_csv(
        self, tmp_path: Path
    ) -> None:
        client = _create_test_client(tmp_path)
        bad_csv = b"ColunaA,ColunaB\n1,2\n"

        resp = client.post(
            "/api/transactions/import",
            files=[("files", ("invalido.csv", bad_csv, "text/csv"))],
        )

        assert resp.status_code == 400
        assert "Colunas obrigatórias ausentes" in resp.json()["detail"]

    def test_returns_400_on_invalid_month_number(self, tmp_path: Path) -> None:
        client = _create_test_client(tmp_path)

        resp = client.get("/api/months/2026/13")

        assert resp.status_code == 400
        assert "mês" in resp.json()["detail"].lower()


class TestRecategorizeEndpoint:
    """Reclassificação das transações já armazenadas com as regras atuais."""

    def test_recategorize_applies_current_rules_to_stored_rows(
        self, tmp_path: Path
    ) -> None:
        client = _create_test_client(tmp_path)
        assert client.post("/api/transactions/recategorize").json() == {
            "total_transactions": 0,
            "changed_transactions": 0,
        }

        csv_content = (
            "Data,Valor,Identificador,Descrição\n"
            "05/03/2026,-1500.00,id-fatura,Pagamento de fatura\n"
            "06/03/2026,-50.00,id-pix-pessoa,Transferência enviada pelo Pix - "
            "Fulano de Tal - •••.123.456-•• - MERCADO PAGO IP LTDA. (0323) "
            "Agência: 1 Conta: 1234567-8\n"
        )
        client.post(
            "/api/transactions/import",
            files=[("files", ("extrato.csv", csv_content.encode(), "text/csv"))],
        )

        # Simula categorias antigas (gravadas antes das regras atuais)
        from src.storage.sqlite import load_transactions, save_transactions

        db_path = tmp_path / "api_test.db"
        stale = load_transactions(db_path)
        stale["category"] = "Outros"
        save_transactions(stale, db_path, overwrite_categories=True)

        response = client.post("/api/transactions/recategorize")
        assert response.status_code == 200
        assert response.json() == {"total_transactions": 2, "changed_transactions": 2}

        final = load_transactions(db_path)
        assert dict(zip(final["identifier"], final["category"])) == {
            "id-fatura": "Fatura do cartão",
            "id-pix-pessoa": "Transferências",
        }
