"""Testes unitários para adaptadores HTTP de LLM (Ollama e Gemini) e configuração .env."""

from pathlib import Path
import urllib.error
from typing import Any

import pytest

from src.categorizer.adapters import (
    GeminiLLMClassifier,
    OllamaLLMClassifier,
    create_llm_classifier_from_env,
    parse_dotenv_file,
)
from src.categorizer.llm import LLMClassifier, classify_with_llm_fallback


class TestOllamaAndGeminiAdapters:
    """Testes dos adaptadores concretos usando transporte HTTP injetável."""

    def test_ollama_adapter_satisfies_protocol_and_builds_expected_payload(
        self,
    ) -> None:
        captured: dict[str, Any] = {}

        def fake_post(
            url: str,
            payload: dict[str, Any],
            headers: dict[str, str],
            timeout: float,
        ) -> dict[str, Any]:
            captured["url"] = url
            captured["payload"] = payload
            captured["headers"] = headers
            captured["timeout"] = timeout
            return {"response": "  Alimentação \n"}

        adapter = OllamaLLMClassifier(
            model="llama3.2",
            base_url="http://localhost:11434/",
            http_post_json=fake_post,
        )

        assert isinstance(adapter, LLMClassifier)
        category = classify_with_llm_fallback(
            "Bistrô da Praça",
            ("Alimentação", "Lazer", "Outros"),
            llm_classifier=adapter,
        )

        assert category == "Alimentação"
        assert captured["url"] == "http://localhost:11434/api/generate"
        assert captured["payload"]["model"] == "llama3.2"
        assert captured["payload"]["stream"] is False
        assert captured["payload"]["options"]["temperature"] == 0.0
        assert "Bistrô da Praça" in captured["payload"]["prompt"]

    def test_gemini_adapter_satisfies_protocol_and_sends_api_key_header(
        self,
    ) -> None:
        captured: dict[str, Any] = {}

        def fake_post(
            url: str,
            payload: dict[str, Any],
            headers: dict[str, str],
            timeout: float,
        ) -> dict[str, Any]:
            captured["url"] = url
            captured["payload"] = payload
            captured["headers"] = headers
            return {
                "candidates": [
                    {"content": {"parts": [{"text": "Saúde"}]}}
                ]
            }

        adapter = GeminiLLMClassifier(
            api_key="chave-ficticia-teste",
            model="gemini-2.5-flash",
            http_post_json=fake_post,
        )

        assert isinstance(adapter, LLMClassifier)
        category = classify_with_llm_fallback(
            "Clínica Vida",
            ("Alimentação", "Saúde", "Outros"),
            llm_classifier=adapter,
        )

        assert category == "Saúde"
        assert (
            captured["url"]
            == "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
        )
        assert captured["headers"] == {"x-goog-api-key": "chave-ficticia-teste"}
        assert captured["payload"]["generationConfig"]["temperature"] == 0.0

    def test_gemini_adapter_handles_unexpected_empty_candidates_gracefully(
        self,
    ) -> None:
        adapter = GeminiLLMClassifier(
            api_key="chave-ficticia",
            http_post_json=lambda *_: {"candidates": []},
        )

        category = classify_with_llm_fallback(
            "Loja X",
            ("Alimentação", "Outros"),
            llm_classifier=adapter,
        )
        assert category == "Outros"


class TestEnvConfigurationFactory:
    """Testes para leitura de .env e instanciação do provedor configurado."""

    def test_defaults_to_none_mode_when_env_is_empty(self, tmp_path: Path) -> None:
        provider, classifier = create_llm_classifier_from_env(
            env={},
            env_file=tmp_path / "nao_existe.env",
        )
        assert provider == "none"
        assert classifier is None

    def test_reads_ollama_settings_from_dotenv_file(self, tmp_path: Path) -> None:
        dotenv = tmp_path / ".env"
        dotenv.write_text(
            "# Comentário\n"
            "LLM_PROVIDER=ollama\n"
            'OLLAMA_MODEL="qwen2.5:7b"\n'
            "OLLAMA_BASE_URL=http://127.0.0.1:11434\n",
            encoding="utf-8",
        )

        parsed = parse_dotenv_file(dotenv)
        assert parsed["OLLAMA_MODEL"] == "qwen2.5:7b"

        provider, classifier = create_llm_classifier_from_env(
            env={},
            env_file=dotenv,
        )
        assert provider == "ollama"
        assert isinstance(classifier, OllamaLLMClassifier)
        assert classifier.model == "qwen2.5:7b"

    def test_explicit_env_overrides_dotenv_file_and_creates_gemini(
        self, tmp_path: Path
    ) -> None:
        dotenv = tmp_path / ".env"
        dotenv.write_text("LLM_PROVIDER=none\n", encoding="utf-8")

        provider, classifier = create_llm_classifier_from_env(
            env={"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "minha-chave"},
            env_file=dotenv,
        )
        assert provider == "gemini"
        assert isinstance(classifier, GeminiLLMClassifier)

    def test_raises_when_gemini_selected_without_api_key(
        self, tmp_path: Path
    ) -> None:
        with pytest.raises(ValueError, match="GEMINI_API_KEY"):
            create_llm_classifier_from_env(
                env={"LLM_PROVIDER": "gemini"},
                env_file=tmp_path / "vazio.env",
            )

    def test_raises_on_unknown_provider(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="LLM_PROVIDER inválido"):
            create_llm_classifier_from_env(
                env={"LLM_PROVIDER": "desconhecido"},
                env_file=tmp_path / "vazio.env",
            )


class TestGeminiBatchClassification:
    """Modo lote do Gemini: uma requisição, JSON estruturado e enum fechado."""

    @staticmethod
    def _response(text: str) -> dict[str, Any]:
        return {"candidates": [{"content": {"parts": [{"text": text}]}}]}

    def test_defaults_to_free_tier_model(self) -> None:
        adapter = GeminiLLMClassifier(api_key="chave-ficticia")
        assert adapter.model == "gemini-3.5-flash-lite"

    def test_sends_single_request_with_enum_schema_and_maps_ids(self) -> None:
        captured: list[dict[str, Any]] = []

        def fake_post(
            url: str,
            payload: dict[str, Any],
            headers: dict[str, str],
            timeout: float,
        ) -> dict[str, Any]:
            captured.append(payload)
            return self._response(
                '[{"id": 2, "category": "Alimentação"}, {"id": 1, "category": "Lazer"},'
                ' {"id": 99, "category": "Lazer"}, {"id": true, "category": "Lazer"}]'
            )

        adapter = GeminiLLMClassifier(
            api_key="chave-ficticia", http_post_json=fake_post
        )
        categories = ("Alimentação", "Lazer", "Outros")
        answers = adapter.classify_batch(
            ["CINEMA FICTICIO", "PIZZARIA FICTICIA", "LOJA SEM RESPOSTA"],
            categories,
        )

        assert answers == {
            "CINEMA FICTICIO": "Lazer",
            "PIZZARIA FICTICIA": "Alimentação",
        }
        assert len(captured) == 1
        config = captured[0]["generationConfig"]
        assert config["temperature"] == 0.0
        assert config["responseMimeType"] == "application/json"
        enum = config["responseSchema"]["items"]["properties"]["category"]["enum"]
        assert enum == list(categories)
        prompt = captured[0]["contents"][0]["parts"][0]["text"]
        assert "1. CINEMA FICTICIO" in prompt
        assert "3. LOJA SEM RESPOSTA" in prompt

    @pytest.mark.parametrize("text", ["não é json", '{"id": 1}'])
    def test_invalid_json_returns_empty_mapping(self, text: str) -> None:
        adapter = GeminiLLMClassifier(
            api_key="chave-ficticia",
            http_post_json=lambda *args: self._response(text),
        )
        assert adapter.classify_batch(["X"], ("Lazer", "Outros")) == {}


class TestGeminiRetry:
    """Novas tentativas em erros transitórios da cota gratuita."""

    @staticmethod
    def _http_error(code: int) -> urllib.error.HTTPError:
        return urllib.error.HTTPError(
            "https://exemplo.invalid", code, "erro", hdrs=None, fp=None  # type: ignore[arg-type]
        )

    def test_retries_on_503_then_succeeds_with_exponential_wait(self) -> None:
        attempts: list[int] = []
        waits: list[float] = []

        def flaky_post(*args: Any) -> dict[str, Any]:
            attempts.append(1)
            if len(attempts) < 3:
                raise self._http_error(503)
            return {"candidates": [{"content": {"parts": [{"text": "Lazer"}]}}]}

        adapter = GeminiLLMClassifier(
            api_key="chave-ficticia",
            http_post_json=flaky_post,
            retry_base_seconds=1.0,
            sleep=waits.append,
        )
        assert adapter.classify("CINEMA FICTICIO", ("Lazer", "Outros")) == "Lazer"
        assert len(attempts) == 3
        assert waits == [1.0, 2.0]

    @pytest.mark.parametrize(("code", "expected_attempts"), [(404, 1), (429, 3)])
    def test_gives_up_on_permanent_errors_or_after_max_retries(
        self, code: int, expected_attempts: int
    ) -> None:
        attempts: list[int] = []

        def failing_post(*args: Any) -> dict[str, Any]:
            attempts.append(1)
            raise self._http_error(code)

        adapter = GeminiLLMClassifier(
            api_key="chave-ficticia",
            http_post_json=failing_post,
            max_retries=2,
            sleep=lambda seconds: None,
        )
        with pytest.raises(urllib.error.HTTPError):
            adapter.classify_batch(["X"], ("Lazer", "Outros"))
        assert len(attempts) == expected_attempts
