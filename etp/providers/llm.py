"""LLM calls through any OpenAI-compatible chat-completions API (DeepSeek by default).

Set LLM_API_KEY, and optionally LLM_BASE_URL / LLM_MODEL, to use OpenAI, Together, Groq, a
local vLLM or Ollama server, etc. Temperature 0 and JSON mode, so the same evidence gives the
same verdict. Cached in data/cache/llm/ by prompt hash.
"""
from __future__ import annotations

import hashlib
import json
import time

import requests

from ..common import ROOT, env, need

CACHE = ROOT / "data" / "cache" / "llm"


def llm_json(system: str, user: str, retries: int = 3) -> dict:
    CACHE.mkdir(parents=True, exist_ok=True)
    base = env("LLM_BASE_URL", "https://api.deepseek.com").rstrip("/")
    model = env("LLM_MODEL", "deepseek-chat")
    f = CACHE / (hashlib.md5(f"{base}|{model}|{system}|{user}".encode()).hexdigest() + ".json")
    if f.exists():
        return json.loads(f.read_text())
    need("LLM_API_KEY")
    for a in range(retries):
        try:
            r = requests.post(f"{base}/chat/completions", timeout=120,
                              headers={"Authorization": f"Bearer {env('LLM_API_KEY')}",
                                       "Content-Type": "application/json"},
                              json={"model": model, "temperature": 0, "response_format": {"type": "json_object"},
                                    "messages": [{"role": "system", "content": system},
                                                 {"role": "user", "content": user}]})
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(3 * (a + 1))
                continue
            r.raise_for_status()
            out = json.loads(r.json()["choices"][0]["message"]["content"])
            f.write_text(json.dumps(out))
            return out
        except (requests.RequestException, ValueError, KeyError) as e:
            if a == retries - 1:
                return {"error": str(e)[:200]}
            time.sleep(2 * (a + 1))
    return {"error": "rate limited"}
