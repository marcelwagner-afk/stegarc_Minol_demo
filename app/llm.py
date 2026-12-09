"""Optionales Sprachmodell für Copilot und Z-Code-Erklärung.

Reihenfolge: OLLAMA_URL (lokal, Daten bleiben im Haus) → ANTHROPIC_API_KEY → aus.
Ohne Modell liefern Copilot und Z-Code-Analyse regelbasierte Ergebnisse.
"""
import os


def available() -> str | None:
    if os.environ.get("OLLAMA_URL"):
        return "ollama"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    return None


def complete(system: str, prompt: str, max_tokens: int = 600) -> str | None:
    kind = available()
    try:
        import httpx
        if kind == "ollama":
            r = httpx.post(os.environ["OLLAMA_URL"].rstrip("/") + "/api/chat", timeout=120, json={
                "model": os.environ.get("OLLAMA_MODEL", "qwen2.5:14b"), "stream": False,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
            return r.json()["message"]["content"].strip()
        if kind == "anthropic":
            r = httpx.post("https://api.anthropic.com/v1/messages", timeout=120, headers={
                "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}, json={
                "model": os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5"), "max_tokens": max_tokens,
                "system": system, "messages": [{"role": "user", "content": prompt}]})
            return "".join(b.get("text", "") for b in r.json().get("content", [])).strip()
    except Exception as e:  # Modell nicht erreichbar: regelbasiert weiter
        return f"(Modell nicht erreichbar: {e.__class__.__name__})"
    return None
