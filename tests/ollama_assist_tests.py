from __future__ import annotations

from ai_modules.ollama_assist.ollama_assist import OllamaAssist, OllamaConfig


def main() -> int:
    config = OllamaConfig(enabled=True)
    assist = OllamaAssist(config)
    if not assist.is_available():
        print("Ollama not available (expected if not installed/running).")
        return 0

    text = assist.generate_explanation("Explain the system status in one short sentence.")
    print("Generated:", text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
