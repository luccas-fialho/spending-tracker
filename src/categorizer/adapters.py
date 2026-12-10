"""Adaptadores HTTP opcionais (Ollama e Gemini) e fábrica configurável via .env."""

from collections.abc import Callable, Mapping, Sequence
import json
import os
from pathlib import Path
from typing import Any
from urllib import request as urllib_request

from src.categorizer.llm import DEFAULT_LLM_TEMPERATURE, LLMClassifier

HttpPostJsonFn = Callable[
    [str, dict[str, Any], dict[str, str], float],
    dict[str, Any],
]

DEFAULT_OLLAMA_MODEL = "llama3.2"
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


def _default_http_post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout_seconds: float,
) -> dict[str, Any]:
    """Envia requisição HTTP POST com JSON usando apenas a biblioteca padrão."""
    body = json.dumps(payload).encode("utf-8")
    merged_headers = {"Content-Type": "application/json", **headers}
    req = urllib_request.Request(
        url=url,
        data=body,
        headers=merged_headers,
        method="POST",
    )
    with urllib_request.urlopen(req, timeout=timeout_seconds) as response:
        raw_text = response.read().decode("utf-8")
    parsed = json.loads(raw_text)
    if not isinstance(parsed, dict):
        raise ValueError("Resposta JSON inesperada do provedor de LLM.")
    return parsed


def build_classification_prompt(
    description: str,
    categories: Sequence[str],
) -> str:
    """Monta prompt determinístico instruindo resposta restrita à lista fechada."""
    options = ", ".join(categories)
    return (
        "Você é um classificador financeiro de extratos bancários brasileiros.\n"
        f"Categorias permitidas: [{options}].\n"
        "Escolha EXATAMENTE UMA categoria da lista acima para a transação abaixo.\n"
        "Responda SOMENTE com o nome exato da categoria escolhida, sem explicações.\n"
        "Se não for possível identificar com segurança, responda Outros.\n"
        f"Descrição da transação: {description}"
    )


class OllamaLLMClassifier:
    """Adaptador local para a API HTTP do Ollama compatível com ``LLMClassifier``."""

    def __init__(
        self,
        model: str = DEFAULT_OLLAMA_MODEL,
        base_url: str = DEFAULT_OLLAMA_BASE_URL,
        timeout_seconds: float = 10.0,
        http_post_json: HttpPostJsonFn = _default_http_post_json,
    ) -> None:
        if not model.strip():
            raise ValueError("O nome do modelo do Ollama não pode ser vazio.")
        self.model = model.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._http_post_json = http_post_json

    def classify(
        self,
        description: str,
        categories: Sequence[str],
        *,
        temperature: float = DEFAULT_LLM_TEMPERATURE,
    ) -> str | None:
        """Envia prompt ao endpoint ``/api/generate`` do Ollama com stream desativado."""
        url = f"{self.base_url}/api/generate"
        payload: dict[str, Any] = {
            "model": self.model,
            "prompt": build_classification_prompt(description, categories),
            "stream": False,
            "options": {"temperature": temperature},
        }
        data = self._http_post_json(url, payload, {}, self.timeout_seconds)
        raw_response = data.get("response")
        return raw_response.strip() if isinstance(raw_response, str) else None


class GeminiLLMClassifier:
    """Adaptador HTTP para a API REST do Google Gemini compatível com ``LLMClassifier``."""

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_GEMINI_MODEL,
        base_url: str = DEFAULT_GEMINI_BASE_URL,
        timeout_seconds: float = 10.0,
        http_post_json: HttpPostJsonFn = _default_http_post_json,
    ) -> None:
        if not api_key.strip():
            raise ValueError("A chave GEMINI_API_KEY não pode ser vazia.")
        if not model.strip():
            raise ValueError("O nome do modelo do Gemini não pode ser vazio.")
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._http_post_json = http_post_json

    def classify(
        self,
        description: str,
        categories: Sequence[str],
        *,
        temperature: float = DEFAULT_LLM_TEMPERATURE,
    ) -> str | None:
        """Envia prompt ao endpoint ``generateContent`` do Gemini REST API."""
        url = f"{self.base_url}/models/{self.model}:generateContent"
        headers = {"x-goog-api-key": self.api_key}
        payload: dict[str, Any] = {
            "contents": [
                {
                    "parts": [
                        {"text": build_classification_prompt(description, categories)}
                    ]
                }
            ],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": 32,
            },
        }
        data = self._http_post_json(url, payload, headers, self.timeout_seconds)
        candidates = data.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            return None
        content = candidates[0].get("content") if isinstance(candidates[0], dict) else None
        parts = content.get("parts") if isinstance(content, dict) else None
        if not isinstance(parts, list) or not parts or not isinstance(parts[0], dict):
            return None
        text = parts[0].get("text")
        return text.strip() if isinstance(text, str) else None


def parse_dotenv_file(env_path: str | Path = ".env") -> dict[str, str]:
    """Lê pares ``CHAVE=VALOR`` de um arquivo ``.env`` simples, caso exista."""
    path = Path(env_path)
    if not path.is_file():
        return {}

    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, raw_val = line.split("=", 1)
        cleaned_key = key.strip()
        cleaned_val = raw_val.strip()
        if (
            len(cleaned_val) >= 2
            and cleaned_val[0] == cleaned_val[-1]
            and cleaned_val[0] in {"'", '"'}
        ):
            cleaned_val = cleaned_val[1:-1]
        if cleaned_key:
            values[cleaned_key] = cleaned_val
    return values


def resolve_runtime_settings(
    env: Mapping[str, str] | None = None,
    env_file: str | Path | None = ".env",
) -> dict[str, str]:
    """Combina variáveis do arquivo ``.env`` com as variáveis de ambiente ativas."""
    merged: dict[str, str] = {}
    if env_file is not None:
        merged.update(parse_dotenv_file(env_file))
    source_env = os.environ if env is None else env
    merged.update(source_env)
    return merged


def create_llm_classifier_from_env(
    env: Mapping[str, str] | None = None,
    env_file: str | Path | None = ".env",
) -> tuple[str, LLMClassifier | None]:
    """Instancia o adaptador de LLM configurado (retorna ``('none', None)`` por padrão)."""
    settings = resolve_runtime_settings(env=env, env_file=env_file)
    provider = settings.get("LLM_PROVIDER", "none").strip().lower() or "none"

    if provider == "none":
        return "none", None

    if provider == "ollama":
        model = settings.get("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL).strip() or DEFAULT_OLLAMA_MODEL
        base_url = (
            settings.get("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL).strip()
            or DEFAULT_OLLAMA_BASE_URL
        )
        return "ollama", OllamaLLMClassifier(model=model, base_url=base_url)

    if provider == "gemini":
        api_key = settings.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise ValueError(
                "A variável GEMINI_API_KEY é obrigatória quando LLM_PROVIDER=gemini."
            )
        model = settings.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
        return "gemini", GeminiLLMClassifier(api_key=api_key, model=model)

    raise ValueError(
        f"Provedor LLM_PROVIDER inválido ({provider!r}): use 'none', 'ollama' ou 'gemini'."
    )
