# spending-tracker

[Português](README.md) · **English**

A full stack **Python + React/TypeScript** app that organizes personal spending from Nubank CSV bank statements, with **hybrid categorization** (a deterministic JSON rules engine + an optional LLM fallback) and **interactive monthly charts** in Plotly.

---

## Features

1. **CSV statement import**: upload one or more Nubank account statement `.csv` files, with automatic encoding detection (`UTF-8`, `UTF-8 BOM`, `CP1252`, `Latin-1`) and automatic deduplication across overlapping statements.
2. **Hybrid spending categorization**:
   - **Counterparty extraction**: for Pix, wire transfers (TED), debit purchases and boletos, only the name of the recipient/sender is classified (bank, branch, account and ID number are discarded). Pix to/from **individuals** (masked CPF) goes straight to `"Transferências"` (transfers), with no rules or LLM: people's names never leave the machine.
   - **Rules in an external JSON file** (`config/categories.json`): Unicode normalization (lowercase, accents and special symbols removed) + whole-word matching (`\b`), with priority to the most specific rule.
   - **Decoupled LLM fallback (optional)**: an `LLMClassifier` interface with a closed list of categories and `temperature=0`, compatible with **local Ollama** or the **Google Gemini API** (free `gemini-3.5-flash-lite` model, batched: one request for up to 50 merchants), configured via `.env` (disabled by default, no external key required).
   - **Recategorization**: the "Atualizar categorias" (update categories) button (`POST /api/transactions/recategorize`) reapplies the current rules and the LLM to every saved transaction.
   - **Safe final fallback**: unidentified transactions, exact ties between different categories, or LLM failures/unavailability automatically fall into `"Outros"` (other), or into `"Pix"` when the unidentified transaction was a Pix.
3. **Monthly dashboard (mobile-first)**: the month's spending compared with the previous month, income, expenses and account balance, a day-by-day cumulative spending line against the previous month (Plotly), categories as sorted bars that filter the list on tap, and transactions grouped by day, with a readable counterparty name.

---

## Engineering Decisions

- **Monetary accuracy without `float`**: money values never go through floating point in calculations. CSV parsing keeps the raw text, converts values via `Decimal` into **integer cents (`int64`)** and keeps integers all the way into the numeric arrays of the Plotly charts.
- **Net spending view**: `value_in_cents` keeps the original sign (negative = outflow, positive = inflow), so refunds and chargebacks in the same category offset the month's net spending without distorting the totals.
- **Pure layered architecture**:
  - Domain and aggregation functions work strictly as pure `DataFrame -> DataFrame` transformations in `pandas`, with no disk I/O and no coupling to the interface.
  - **SQLite** (native `sqlite3`) acts only as local persistence (`identifier TEXT PRIMARY KEY`), keeping categories already assigned so that previously imported transactions are **never reprocessed by the LLM**.
- **No heavy LLM SDKs**: the optional Ollama and Gemini adapters use only `urllib.request` from the Python standard library.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Core & Data** | Python 3.11+, `pandas`, `sqlite3`, `Decimal` |
| **Visualization** | `plotly` (Python JSON) + `plotly.js-dist-min` (Frontend) |
| **Backend API** | FastAPI, Pydantic v2, Uvicorn |
| **Web Frontend** | React 19, TypeScript, Vite, Tailwind CSS |
| **Tests & Quality** | `pytest`, FastAPI `TestClient` (`httpx2`), `tsc --strict` |
| **Management** | `uv` (`pyproject.toml` / `uv.lock`) and `npm` |

---

## Project Structure

```text
spending-tracker/
├── config/
│   └── categories.json       # External keyword-based categorization rules
├── src/
│   ├── schema.py             # Contract and validation of the standardized DataFrame
│   ├── parser/
│   │   └── nubank.py         # Safe parsing (no float), CSV cleanup and deduplication
│   ├── storage/
│   │   └── sqlite.py         # SQLite persistence that preserves categories
│   ├── categorizer/
│   │   ├── description.py    # Pix/debit counterparty and individual detection
│   │   ├── rules.py          # Text normalization, \b regex and specificity
│   │   ├── llm.py            # LLMClassifier protocol and closed-list validation
│   │   ├── adapters.py       # Optional HTTP adapters (Ollama/Gemini) and .env
│   │   └── hybrid.py         # Pure DataFrame -> DataFrame pipeline
│   ├── analytics/
│   │   └── monthly.py        # Monthly filtering and net spending aggregation
│   ├── charts/
│   │   └── monthly.py        # Exact BRL formatting and monthly Plotly figures
│   └── api/
│       ├── app.py            # FastAPI REST endpoints
│       └── schemas.py        # Pydantic response models
├── frontend/                 # React + TypeScript + Vite + Tailwind + Plotly.js SPA
├── tests/                    # 193 unit and integration tests (pytest)
├── data/                     # SQLite database and local statements (ignored by Git)
└── .env.example              # Example of optional LLM and path settings
```

---

## Running Locally

### Prerequisites

- **Python 3.11+** and [`uv`](https://docs.astral.sh/uv/)
- **Node.js 20+** and `npm`

### 1. Clone and install dependencies

```bash
git clone https://github.com/luccas-fialho/spending-tracker.git
cd spending-tracker

# Python environment (.venv)
uv sync

# Frontend dependencies
npm --prefix frontend install
```

### 2. Optional LLM setup (`.env`)

By default, the project runs 100% locally with only the JSON rules engine (`LLM_PROVIDER=none`). To enable the LLM fallback for unknown descriptions:

```bash
cp .env.example .env
```

Edit `.env` and set `LLM_PROVIDER=ollama` (with Ollama running locally) or `LLM_PROVIDER=gemini` (providing `GEMINI_API_KEY`).

For free Gemini, create the key in [Google AI Studio](https://aistudio.google.com/apikey) without enabling billing. On the free tier, Google may use the content sent to improve its products: only merchant/company names are sent (Pix to individuals never goes through the LLM).

### 3. Start the Backend and Frontend

In two separate terminals:

```bash
# Terminal 1 — FastAPI API at http://127.0.0.1:8000 (Swagger at /docs)
uv run uvicorn src.api.app:app --reload
```

```bash
# Terminal 2 — Web interface at http://localhost:5173
npm --prefix frontend run dev
```

Open **`http://localhost:5173`** in your browser and import your `.csv` files.

---

## Supported CSV Format (Nubank Account)

The importer expects CSV files with a `,` separator, dates as `DD/MM/YYYY` and values with a decimal point (negative for outflows, positive for inflows). The column names are in Portuguese, as exported by Nubank:

```csv
Data,Valor,Identificador,Descrição
05/03/2026,4500.00,65f1a2b3-0001,Transferência recebida pelo Pix - Salário
10/03/2026,-62.40,65f1a2b3-0002,Compra no débito - iFood
12/03/2026,-28.50,65f1a2b3-0003,Compra no débito - Uber
```

> **Privacy**: your real statements and the local SQLite database live in `data/`, which is set in `.gitignore` so it never enters version control.

---

## Running the Tests

```bash
# Full suite for the core, LLM adapters and REST API
uv run pytest -v

# Strict TypeScript type checking and frontend production build
npm --prefix frontend run build
```

---

## Next Steps

- **Credit card bill**: import the Nubank credit card bill CSV to break down what currently shows up as a single `"Pagamento de fatura"` (bill payment), without counting the same expense twice (payment from the account + purchases on the bill).
- **More banks**: one parser per bank (Inter, Itaú, C6, Banco do Brasil, etc.) converting to the same standardized `DataFrame`, with automatic file format detection; also consider the OFX format, common to many banks.
- **Manual category correction**: change a transaction's category in the interface and, optionally, turn the correction into a rule for future imports.
- **Cross-month view**: spending by category over the year and monthly averages.
- **Budget per category**: set a monthly limit and track how much has been used.
- **Dark mode**, with chart colors also validated for dark backgrounds.
