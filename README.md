# spending-tracker

**Português** · [English](README.en.md)

Aplicação fullstack em **Python + React/TypeScript** que organiza gastos pessoais a partir de extratos bancários em CSV do Nubank, com **categorização híbrida** (motor determinístico de regras JSON + fallback opcional via LLM) e **gráficos mensais interativos** em Plotly.

---

## Funcionalidades

1. **Importação de extratos CSV**: upload de um ou múltiplos arquivos `.csv` do extrato de conta do Nubank, com detecção automática de encoding (`UTF-8`, `UTF-8 BOM`, `CP1252`, `Latin-1`) e deduplicação automática entre extratos sobrepostos.
2. **Categorização híbrida de gastos**:
   - **Leitura da contraparte**: em Pix, TED, compras no débito e boletos, só o nome de quem recebeu/enviou é classificado (banco, agência, conta e documento são descartados). Pix de/para **pessoa física** (CPF mascarado) vai direto para `"Transferências"`, sem regras nem LLM — nomes de pessoas nunca saem da máquina.
   - **Regras em JSON externo** (`config/categories.json`): normalização Unicode (minúsculas, remoção de acentos e símbolos especiais) + busca por palavra(s) inteira(s) (`\b`) com prioridade para a regra mais específica.
   - **Fallback desacoplado via LLM (opcional)**: interface `LLMClassifier` com lista fechada de categorias e `temperature=0`, compatível com **Ollama local** ou **Google Gemini API** (modelo gratuito `gemini-3.5-flash-lite`, em lote: uma requisição para até 50 estabelecimentos) via `.env` (desativado por padrão, sem exigir chave externa).
   - **Reclassificação**: o botão "Atualizar categorias" (`POST /api/transactions/recategorize`) reaplica as regras atuais e o LLM a todas as transações salvas.
   - **Fallback final seguro**: transações não identificadas, empates exatos entre categorias distintas ou falhas/indisponibilidade do LLM caem automaticamente em `"Outros"` — ou em `"Pix"`, quando a transação não identificada foi feita via Pix.
3. **Painel do mês (mobile-first)**: gasto do mês com comparação ao mês anterior, entradas, saídas e saldo da conta, linha do gasto acumulado dia a dia contra o mês anterior (Plotly), categorias em barras ordenadas que filtram a lista ao toque e movimentações agrupadas por dia, com nome legível da contraparte.

---

## Decisões de Engenharia

- **Exatidão monetária sem `float`**: valores monetários nunca passam por ponto flutuante em cálculos. A leitura do CSV preserva texto bruto, converte valores via `Decimal` para **centavos inteiros (`int64`)** e mantém inteiros até nos vetores numéricos dos gráficos Plotly.
- **Visão de gasto líquido**: `value_in_cents` preserva o sinal original (negativo = saída, positivo = entrada), permitindo que estornos e reembolsos na mesma categoria abatam o gasto líquido do mês sem distorcer os totais.
- **Arquitetura em camadas puras**:
  - Funções de domínio e agregação operam estritamente como transformações puras `DataFrame -> DataFrame` em `pandas`, sem I/O de disco nem acoplamento com interface.
  - O **SQLite** (`sqlite3` nativo) atua exclusivamente como persistência local (`identifier TEXT PRIMARY KEY`), preservando categorias já atribuídas para **nunca reprocessar no LLM** transações importadas anteriormente.
- **Zero SDKs pesados para LLM**: os adaptadores opcionais de Ollama e Gemini usam apenas `urllib.request` da biblioteca padrão do Python.

---

## Stack Tecnológica

| Camada | Tecnologias |
| :--- | :--- |
| **Core & Dados** | Python 3.11+, `pandas`, `sqlite3`, `Decimal` |
| **Visualização** | `plotly` (Python JSON) + `plotly.js-dist-min` (Frontend) |
| **Backend API** | FastAPI, Pydantic v2, Uvicorn |
| **Frontend Web** | React 19, TypeScript, Vite, Tailwind CSS |
| **Testes & Qualidade** | `pytest`, FastAPI `TestClient` (`httpx2`), `tsc --strict` |
| **Gerenciamento** | `uv` (`pyproject.toml` / `uv.lock`) e `npm` |

---

## Estrutura do Projeto

```text
spending-tracker/
├── config/
│   └── categories.json       # Regras externas de categorização por palavras-chave
├── src/
│   ├── schema.py             # Contrato e validação do DataFrame padronizado
│   ├── parser/
│   │   └── nubank.py         # Leitura segura (sem float), limpeza e deduplicação CSV
│   ├── storage/
│   │   └── sqlite.py         # Persistência SQLite com preservação de categorias
│   ├── categorizer/
│   │   ├── description.py    # Contraparte do Pix/débito e detecção de pessoa física
│   │   ├── rules.py          # Normalização textual, regex \b e especificidade
│   │   ├── llm.py            # Protocolo LLMClassifier e validação de lista fechada
│   │   ├── adapters.py       # Adaptadores HTTP opcionais (Ollama/Gemini) e .env
│   │   └── hybrid.py         # Pipeline puro DataFrame -> DataFrame
│   ├── analytics/
│   │   └── monthly.py        # Filtragem mensal e agregação de gasto líquido
│   ├── charts/
│   │   └── monthly.py        # Formatação BRL exata e figuras Plotly mensais
│   └── api/
│       ├── app.py            # Endpoints REST FastAPI
│       └── schemas.py        # Modelos Pydantic de resposta
├── frontend/                 # SPA React + TypeScript + Vite + Tailwind + Plotly.js
├── tests/                    # 193 testes unitários e de integração (pytest)
├── data/                     # Banco SQLite e extratos locais (ignorado pelo Git)
└── .env.example              # Exemplo de configuração opcional de LLM e caminhos
```

---

## Como Executar Localmente

### Pré-requisitos

- **Python 3.11+** e [`uv`](https://docs.astral.sh/uv/)
- **Node.js 20+** e `npm`

### 1. Clonar e instalar dependências

```bash
git clone https://github.com/luccas-fialho/spending-tracker.git
cd spending-tracker

# Ambiente Python (.venv)
uv sync

# Dependências do frontend
npm --prefix frontend install
```

### 2. Configuração opcional de LLM (`.env`)

Por padrão, o projeto roda 100% local apenas com o motor de regras JSON (`LLM_PROVIDER=none`). Caso deseje ativar o fallback por LLM para descrições desconhecidas:

```bash
cp .env.example .env
```

Edite o `.env` escolhendo `LLM_PROVIDER=ollama` (com Ollama rodando localmente) ou `LLM_PROVIDER=gemini` (informando `GEMINI_API_KEY`).

Para o Gemini gratuito, gere a chave no [Google AI Studio](https://aistudio.google.com/apikey) sem ativar faturamento. Na cota gratuita, o Google pode usar o conteúdo enviado para melhorar seus produtos: só nomes de estabelecimentos/empresas são enviados (Pix para pessoa física não passa pelo LLM).

### 3. Iniciar Backend e Frontend

Em dois terminais separados:

```bash
# Terminal 1 — API FastAPI em http://127.0.0.1:8000 (Swagger em /docs)
uv run uvicorn src.api.app:app --reload
```

```bash
# Terminal 2 — Interface Web em http://localhost:5173
npm --prefix frontend run dev
```

Acesse **`http://localhost:5173`** no navegador e importe seus arquivos `.csv`.

---

## Formato de CSV Suportado (Nubank Conta)

O importador espera arquivos CSV com separador `,`, data em `DD/MM/YYYY` e valores com ponto decimal (negativos para saídas, positivos para entradas):

```csv
Data,Valor,Identificador,Descrição
05/03/2026,4500.00,65f1a2b3-0001,Transferência recebida pelo Pix - Salário
10/03/2026,-62.40,65f1a2b3-0002,Compra no débito - iFood
12/03/2026,-28.50,65f1a2b3-0003,Compra no débito - Uber
```

> **Privacidade**: seus extratos reais e o banco SQLite local ficam em `data/`, que está configurado no `.gitignore` para nunca entrar no controle de versão.

---

## Executando os Testes

```bash
# Suíte completa do core, adaptadores LLM e API REST
uv run pytest -v

# Verificação estrita de tipos TypeScript e build de produção do frontend
npm --prefix frontend run build
```

---

## Próximos Passos

- **Fatura do cartão de crédito**: importar o CSV da fatura do Nubank para detalhar o que hoje aparece como um único `"Pagamento de fatura"`, sem contar o mesmo gasto duas vezes (pagamento na conta + compras na fatura).
- **Mais bancos**: um parser por banco (Inter, Itaú, C6, Banco do Brasil etc.) convertendo para o mesmo `DataFrame` padronizado, com detecção automática do formato do arquivo; avaliar também o formato OFX, comum a vários bancos.
- **Correção manual de categoria**: trocar a categoria de uma transação pela interface e, opcionalmente, transformar a correção em regra para as próximas importações.
- **Visão entre meses**: evolução dos gastos por categoria ao longo do ano e médias mensais.
- **Orçamento por categoria**: definir um limite mensal e acompanhar quanto já foi usado.
- **Modo escuro**, com as cores dos gráficos validadas também para fundo escuro.
