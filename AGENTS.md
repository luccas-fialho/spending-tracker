# Organizador de Gastos

Aplicação em Python para organizar gastos pessoais a partir de extratos bancários em CSV.

## Requisitos funcionais

1. **Importar extratos em CSV**: o usuário fornece um ou mais arquivos CSV de extrato.
2. **Categorizar gastos**: o sistema separa cada transação por categoria (ex.: alimentação, transporte, moradia, lazer).
3. **Gráficos do mês**: visualização dos gastos por categoria dentro de um mês selecionado.

## Stack

- Python 3.11+
- pandas (leitura, limpeza e agregação dos dados)
- Biblioteca de gráficos: plotly (gráficos interativos para portfólio)
- Testes: pytest (com `httpx` para `TestClient`)
- Backend API: FastAPI + Uvicorn
- Frontend Web: React + TypeScript + Vite + Tailwind CSS + Plotly.js
- LLM opcional: adaptadores HTTP padrão (`urllib.request`) para Ollama local ou API Gemini, desativados por padrão (`LLM_PROVIDER=none` via `.env`)

## Convenções

- Código, nomes de variáveis, funções e módulos em **inglês**; comentários, docstrings, mensagens ao usuário e documentação em **português**.
- Estilo PEP 8, com type hints em funções públicas.
- Lógica de negócio separada de I/O e de apresentação: funções de processamento recebem e devolvem `DataFrame`, sem ler arquivos nem imprimir.
- Valores monetários: nunca usar `float` para cálculos que precisem de exatidão; a abordagem definida é **centavos inteiros**.
- Datas sempre convertidas para `datetime` na importação; o mês de referência é derivado delas.
- Dados reais do usuário (extratos) **nunca** entram no git: ficam em `data/` (ignorado). Fixtures de teste usam dados fictícios.
- Dependências gerenciadas com `uv` em `pyproject.toml` (e `uv.lock`), dentro de um virtualenv `.venv`.

## Estrutura atual

```
organizador-de-gastos/
├── README.md           # documentação principal do projeto para portfólio
├── AGENTS.md           # instruções do projeto
├── CLAUDE.md           # referencia o AGENTS.md
├── pyproject.toml      # configuração e dependências (uv)
├── uv.lock             # lockfile de dependências
├── .env.example        # variáveis opcionais de LLM (Ollama/Gemini) e caminhos
├── .gitignore          # ignora .venv/, data/, node_modules/, dist/ e bancos locais
├── config/
│   └── categories.json # regras externas de categorização por palavras-chave
├── src/                # código backend e core da aplicação
│   ├── schema.py       # contrato e validação do DataFrame padronizado
│   ├── analytics/
│   │   └── monthly.py  # filtragem e agregação mensal de gastos em centavos
│   ├── api/
│   │   ├── app.py      # endpoints REST FastAPI (upload CSV, meses e painel)
│   │   └── schemas.py  # contratos Pydantic de resposta
│   ├── categorizer/
│   │   ├── adapters.py # adaptadores HTTP opcionais (Ollama/Gemini) e leitura .env
│   │   ├── description.py # contraparte do Pix/débito e detecção de pessoa física
│   │   ├── rules.py    # normalização, busca por palavra inteira e especificidade
│   │   ├── llm.py      # contrato desacoplado de LLM e fallback seguro
│   │   └── hybrid.py   # pipeline puro DataFrame -> DataFrame de categorização
│   ├── charts/
│   │   └── monthly.py  # formatação BRL e gráficos interativos mensais (Plotly)
│   ├── parser/
│   │   └── nubank.py   # importação e limpeza do extrato Nubank
│   └── storage/
│       └── sqlite.py   # persistência local de DataFrames em SQLite
├── frontend/           # SPA React + TypeScript + Vite + Tailwind CSS + Plotly.js
│   ├── package.json
│   ├── vite.config.ts
│   └── src/
│       ├── App.tsx
│       ├── components/
│       ├── services/
│       └── types/
├── tests/              # testes (pytest)
│   ├── test_analytics.py
│   ├── test_api.py
│   ├── test_categorizer.py
│   ├── test_charts.py
│   ├── test_description.py
│   ├── test_llm_adapters.py
│   ├── test_nubank.py
│   └── test_sqlite.py
└── data/               # extratos e saídas locais (fora do git)
```

Ajustar esta seção conforme a estrutura real evoluir.

## Comandos

- Instalar / sincronizar dependências Python: `uv sync`
- Rodar testes do backend/core: `uv run pytest`
- Subir API FastAPI em desenvolvimento: `uv run uvicorn src.api.app:app --reload`
- Instalar dependências do frontend: `npm --prefix frontend install`
- Subir frontend Vite em desenvolvimento: `npm --prefix frontend run dev`
- Build de produção do frontend: `npm --prefix frontend run build`

## Decisões tomadas

- **Entrada (v1 — Nubank extrato de conta)**: CSV com cabeçalho `Data,Valor,Identificador,Descrição`, separador `,`, data em `DD/MM/YYYY`, valor com ponto decimal (negativo = gasto, positivo = receita). Encoding a confirmar na leitura. Suporte a outros bancos/faturas fica para depois.
- **Modelo interno (`DataFrame` padronizado)**:
  - `identifier` (`str`): identificador único da transação (usado para deduplicação entre múltiplos CSVs).
  - `transaction_date` (`datetime`): data da transação.
  - `value_in_cents` (`int`): valor em centavos; o sinal indica direção (negativo = gasto, positivo = receita), preservando visão de gasto líquido.
  - `description` (`str`): descrição vinda do extrato.
  - `category` (`str`): categoria atribuída à transação.

- **Persistência**: SQLite local (`sqlite3` da biblioteca padrão), atuando exclusivamente como camada de armazenamento (carrega/salva `DataFrame`; agregação e lógica de negócio seguem em `pandas`). `identifier` é a `PRIMARY KEY` para deduplicação e para evitar reprocessar transações já categorizadas pelo LLM.
- **Categorização**: abordagem híbrida — (0) leitura da contraparte: em descrições `TIPO - CONTRAPARTE - DOCUMENTO - BANCO...` (Pix, TED, débito, boleto) só o nome da contraparte, sem números soltos, é classificado; Pix/TED de/para pessoa física (CPF mascarado `•••.xxx.xxx-••`) vai direto para `"Transferências"`, sem regras nem LLM (nomes de pessoas não saem da máquina); (1) regras em arquivo JSON externo com normalização de texto (minúsculas, remoção de acentos, substituição de caracteres especiais por espaço) e busca por palavra(s) inteira(s) (`\b`), com prioridade para regra mais específica/longa; em empate exato de especificidade entre categorias diferentes, cai em `"Outros"` (sem depender da ordem do JSON e sem gastar chamada de LLM); (2) fallback via contrato/interface desacoplada de LLM (permite rodar local, API gratuita ou modo sem LLM), passando lista fechada de categorias e `temperature=0`; (3) fallback final `"Outros"` para transações não classificáveis, respostas inválidas do LLM ou LLM indisponível — exceto transações via Pix, que nesse caso vão para `"Pix"` (ex.: intermediadores de pagamento).

- **Visualização e Interface**: `plotly` no Python serializado em JSON para renderização interativa com `plotly.js-dist-min` no frontend; backend REST em **FastAPI** e frontend SPA em **React + TypeScript + Vite + Tailwind CSS**.
- **Layout mobile-first**: uma coluna no celular (mês em abas, resumo, categorias, movimentações por dia), duas no desktop. Cor só onde há dinheiro: interface neutra (tokens em `frontend/src/index.css`), azul `#1A5FB4` para gastos, verde para entradas, cinza `#878F8A` para o mês anterior (cores validadas para contraste e daltonismo).
- **Gráficos do mês**: (1) linha em degraus do gasto acumulado dia a dia, mês selecionado vs. anterior (Plotly, eixos fixos, sem barra de ferramentas); (2) categorias como barras horizontais ordenadas em HTML, uma só cor, que filtram a lista ao toque. Rosca e barras verticais foram removidas.
- **Adaptadores de LLM**: desativado por padrão (`LLM_PROVIDER=none`), com suporte opcional configurável via `.env` para **Ollama local** ou **Google Gemini REST API** usando apenas HTTP da biblioteca padrão (`urllib.request`), respeitando o contrato `LLMClassifier` com `temperature=0` e fallback `"Outros"`.
- **Gemini apenas na cota gratuita**: modelo padrão `gemini-3.5-flash-lite` (gratuito na API). O adaptador implementa o contrato opcional `BatchLLMClassifier` (`classify_batch`): uma requisição por lote de até 50 contrapartes distintas, resposta JSON com `enum` fechado de categorias, para caber nos limites de requisições do plano gratuito. Erros transitórios (429/500/503) são repetidos até 3 vezes com espera exponencial (5s, 10s, 20s) antes do fallback `"Outros"`.
- **Reclassificação**: `POST /api/transactions/recategorize` (botão "Atualizar categorias" no frontend) reaplica regras atuais e LLM a todas as transações salvas, sobrescrevendo categorias.
- **Categorias estruturais**: `"Fatura do cartão"` (pagamento da fatura, cujo detalhamento exige o CSV da fatura, ainda não suportado), `"Transferências"` (pessoa física e `Crédito em conta`) e `"Outros"` para intermediadores de pagamento que escondem a loja real (ex.: `mercado pago`).

## Decisões em aberto

- Nenhuma decisão arquitetural pendente no momento.

## Regras para o Claude

- Seguir este arquivo; se uma instrução do usuário o contradizer, perguntar ou atualizar o arquivo.
- Atualizar este AGENTS.md quando uma decisão em aberto for resolvida.
- Não adicionar dependências ou funcionalidades fora do escopo pedido.
