"""
Bluewave AI engine — one entry point, many providers, automatic fallback.

Order (each step is skipped when not configured or temporarily failing):

    1. Groq            GROQ_API_KEY          (models: GROQ_MODELS, comma separated)
    2. Google Gemini   GEMINI_API_KEY / GOOGLE_API_KEY   (GEMINI_MODELS)
    3. OpenRouter      OPENROUTER_API_KEY    (OPENROUTER_MODELS)
    4. Any OpenAI-compatible endpoint  OPENAI_API_KEY (+ OPENAI_BASE_URL, OPENAI_MODEL)

If every provider fails, callers receive ``None`` and use their own offline
fallback (keyword grading, diagram templates, canned tutor replies...). Nothing
in the platform hard-depends on AI being reachable.

Usage::

    from siteapp.ai_engine import ai_chat, ai_json
    res = ai_chat([{"role": "user", "content": "Hi"}])
    if res: print(res.text, res.provider)
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

log = logging.getLogger("siteapp.ai")

DEFAULT_GROQ_MODELS = "openai/gpt-oss-120b,llama-3.3-70b-versatile,openai/gpt-oss-20b"
DEFAULT_GEMINI_MODELS = "gemini-2.5-flash,gemini-2.0-flash"
DEFAULT_OPENROUTER_MODELS = "meta-llama/llama-3.3-70b-instruct:free,deepseek/deepseek-chat-v3-0324:free"


@dataclass
class AIResult:
    text: str
    provider: str
    model: str

    @property
    def label(self) -> str:
        return f"{self.provider}:{self.model}"


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name, default) or "").strip().strip('"\'')


def _models(var: str, default: str) -> List[str]:
    return [m.strip() for m in _env(var, default).split(",") if m.strip()]


# ---------------------------------------------------------------------------
# Simple circuit breaker so a dead provider doesn't add latency to every call
# ---------------------------------------------------------------------------

_breaker_lock = threading.Lock()
_breaker: Dict[str, float] = {}


def _is_open(key: str) -> bool:
    with _breaker_lock:
        until = _breaker.get(key, 0)
    return until > time.time()


def _trip(key: str, seconds: int) -> None:
    with _breaker_lock:
        _breaker[key] = time.time() + seconds


def _classify(err: Exception) -> str:
    s = str(err).lower()
    if any(x in s for x in ("401", "403", "invalid api key", "unauthorized", "permission")):
        return "auth"
    if any(x in s for x in ("429", "rate limit", "too many requests", "quota")):
        return "rate"
    if any(x in s for x in ("404", "not found", "does not exist", "decommissioned")):
        return "model"
    return "other"


def strip_reasoning(text: str) -> str:
    """Remove <think> blocks emitted by reasoning models."""
    return re.sub(r"<think>[\s\S]*?</think>", "", text or "", flags=re.DOTALL).strip()


# ---------------------------------------------------------------------------
# Providers
# ---------------------------------------------------------------------------

def _groq(messages, temperature, max_tokens, json_mode):
    key = _env("GROQ_API_KEY")
    if not key:
        return None
    try:
        from groq import Groq
    except ImportError:
        return None
    client = Groq(api_key=key, timeout=45)
    for model in _models("GROQ_MODELS", DEFAULT_GROQ_MODELS):
        bkey = f"groq:{model}"
        if _is_open(bkey):
            continue
        try:
            kwargs = dict(model=model, messages=messages, temperature=temperature, max_tokens=max_tokens)
            resp = client.chat.completions.create(**kwargs)
            text = strip_reasoning(resp.choices[0].message.content or "")
            if text:
                return AIResult(text, "groq", model)
        except Exception as e:  # noqa: BLE001
            kind = _classify(e)
            log.warning("Groq %s failed (%s): %s", model, kind, e)
            if kind == "auth":
                _trip("groq:*", 600)
                return None
            _trip(bkey, 60 if kind == "rate" else 900 if kind == "model" else 30)
    return None


def _gemini(messages, temperature, max_tokens, json_mode):
    key = _env("GEMINI_API_KEY") or _env("GOOGLE_API_KEY")
    if not key:
        return None
    system = "\n".join(m["content"] for m in messages if m["role"] == "system")
    convo = [m for m in messages if m["role"] != "system"]
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        return None
    client = genai.Client(api_key=key)
    contents = [
        {"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]}
        for m in convo
    ]
    for model in _models("GEMINI_MODELS", DEFAULT_GEMINI_MODELS):
        bkey = f"gemini:{model}"
        if _is_open(bkey):
            continue
        try:
            cfg = types.GenerateContentConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
                system_instruction=system or None,
                response_mime_type="application/json" if json_mode else None,
            )
            resp = client.models.generate_content(model=model, contents=contents, config=cfg)
            text = strip_reasoning(getattr(resp, "text", "") or "")
            if text:
                return AIResult(text, "gemini", model)
        except Exception as e:  # noqa: BLE001
            kind = _classify(e)
            log.warning("Gemini %s failed (%s): %s", model, kind, e)
            if kind == "auth":
                _trip("gemini:*", 600)
                return None
            _trip(bkey, 60 if kind == "rate" else 900 if kind == "model" else 30)
    return None


def _openai_compatible(name, base_url, key, models, messages, temperature, max_tokens, json_mode, extra_headers=None):
    if not key:
        return None
    import requests
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    headers.update(extra_headers or {})
    for model in models:
        bkey = f"{name}:{model}"
        if _is_open(bkey):
            continue
        try:
            payload = {"model": model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
            if json_mode:
                payload["response_format"] = {"type": "json_object"}
            r = requests.post(f"{base_url.rstrip('/')}/chat/completions", json=payload, headers=headers, timeout=60)
            if r.status_code >= 400:
                raise RuntimeError(f"{r.status_code} {r.text[:200]}")
            data = r.json()
            text = strip_reasoning(data["choices"][0]["message"]["content"] or "")
            if text:
                return AIResult(text, name, model)
        except Exception as e:  # noqa: BLE001
            kind = _classify(e)
            log.warning("%s %s failed (%s): %s", name, model, kind, e)
            if kind == "auth":
                _trip(f"{name}:*", 600)
                return None
            _trip(bkey, 60 if kind == "rate" else 900 if kind == "model" else 30)
    return None


def _openrouter(messages, temperature, max_tokens, json_mode):
    return _openai_compatible(
        "openrouter", "https://openrouter.ai/api/v1", _env("OPENROUTER_API_KEY"),
        _models("OPENROUTER_MODELS", DEFAULT_OPENROUTER_MODELS),
        messages, temperature, max_tokens, json_mode,
        extra_headers={"X-Title": "Bluewave Academy"},
    )


def _openai(messages, temperature, max_tokens, json_mode):
    return _openai_compatible(
        "openai", _env("OPENAI_BASE_URL", "https://api.openai.com/v1"), _env("OPENAI_API_KEY"),
        _models("OPENAI_MODEL", "gpt-4o-mini"),
        messages, temperature, max_tokens, json_mode,
    )


PROVIDERS: Dict[str, Callable] = {
    "groq": _groq,
    "gemini": _gemini,
    "openrouter": _openrouter,
    "openai": _openai,
}


def provider_status() -> Dict[str, bool]:
    """Which providers are configured (for admin diagnostics)."""
    return {
        "groq": bool(_env("GROQ_API_KEY")),
        "gemini": bool(_env("GEMINI_API_KEY") or _env("GOOGLE_API_KEY")),
        "openrouter": bool(_env("OPENROUTER_API_KEY")),
        "openai": bool(_env("OPENAI_API_KEY")),
    }


def is_available() -> bool:
    return any(provider_status().values())


def ai_chat(messages: List[Dict[str, str]], *, temperature: float = 0.3, max_tokens: int = 1500,
            json_mode: bool = False, skip: tuple = ()) -> Optional[AIResult]:
    """Run the provider chain. Returns None when every provider fails."""
    order = [p.strip() for p in _env("AI_PROVIDER_ORDER", "groq,gemini,openrouter,openai").split(",")]
    for name in order:
        fn = PROVIDERS.get(name)
        if not fn or name in skip or _is_open(f"{name}:*"):
            continue
        try:
            res = fn(messages, temperature, max_tokens, json_mode)
        except Exception as e:  # noqa: BLE001 — a provider must never crash the caller
            log.warning("AI provider %s crashed: %s", name, e)
            res = None
        if res:
            return res
    return None


def extract_json(text: str):
    """Pull the first JSON object/array out of a model response."""
    if not text:
        return None
    t = strip_reasoning(text)
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t.strip(), flags=re.MULTILINE)
    for pattern in (r"\{[\s\S]*\}", r"\[[\s\S]*\]"):
        m = re.search(pattern, t)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                continue
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        return None


def ai_json(system: str, user: str, *, temperature: float = 0.2, max_tokens: int = 2000, skip: tuple = ()):
    """Ask for JSON; returns (data, AIResult) or (None, None)."""
    res = ai_chat(
        [{"role": "system", "content": system + "\nRespond with valid JSON only."},
         {"role": "user", "content": user}],
        temperature=temperature, max_tokens=max_tokens, json_mode=True, skip=skip,
    )
    if not res:
        return None, None
    data = extract_json(res.text)
    return data, (res if data is not None else None)
