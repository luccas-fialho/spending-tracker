"""Testes unitários para adaptadores HTTP de LLM (Ollama e Gemini) e configuração .env."""

from pathlib import Path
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
