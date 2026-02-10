# Ollama Assist (Optional, Local-Only)

**Purpose**

`OllamaAssist` provides optional, local-only explanation support. It is intended for
human-readable summaries, elaborations, and narrative explanations of advisory outputs.
It does not affect safety, policy, learning, or decision logic.

**Key Properties**

- Offline-only: uses the local Ollama API at `http://localhost:11434`
- Disabled by default
- Fails silently when unavailable, returning a minimal fallback string
- No writes to any system tables or state

**Usage**

```python
from ai_modules.ollama_assist.ollama_assist import OllamaAssist, OllamaConfig

assist = OllamaAssist(
    OllamaConfig(
        enabled=True,
        model="llama2",
        base_url="http://localhost:11434",
        timeout_seconds=2.0,
    )
)

text = assist.generate_explanation("Explain why a policy suggestion was generated.")
```

**Security Considerations**

- The module only calls local endpoints (no cloud or remote API use).
- It must never be used for safety decisions, policy enforcement, or control logic.
- If the local Ollama service is unavailable, the module returns:
  `Explanation not available offline.`

**Testing**

Run the optional connectivity check:

```
python tests/ollama_assist_tests.py
```
