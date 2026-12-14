"""Gemini API client with retries and a fallback model. Standard library only.

Role: member 1 (agent). The key comes from the environment or Streamlit secrets, never the code.
"""
import json, os, threading, time, urllib.error, urllib.request

# token counts reported by Gemini, summed for this process: the measured basis of the monthly cost estimate
USAGE = {"calls": 0, "input_tokens": 0, "output_tokens": 0}
_USAGE_LOCK = threading.Lock()


class LLMError(Exception):
    pass


def _cfg(name, default=None):
    v = os.environ.get(name)
    if v:
        return v
    try:
        import streamlit as st
        v = st.secrets.get(name, default)
        return default if isinstance(v, str) and v.startswith("paste-") else v
    except Exception:
        return default


def models():
    return [m for m in (_cfg("GEMINI_MODEL", "gemini-3.5-flash-lite"), _cfg("GEMINI_FALLBACK_MODEL")) if m]


def call(system, contents, declarations, timeout=60, attempts=5):
    key = _cfg("GEMINI_API_KEY")
    if not key:
        raise LLMError("مفتاح GEMINI_API_KEY غير مضبوط")
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
            "tools": [{"functionDeclarations": declarations}],
            "toolConfig": {"functionCallingConfig": {"mode": "ANY"}}, "generationConfig": {"temperature": 0}}
    last = None
    for model in models():
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "x-goog-api-key": key})
        for k in range(attempts):
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    data = json.load(r)
                    meta = data.get("usageMetadata", {})
                    with _USAGE_LOCK:
                        USAGE["calls"] += 1
                        USAGE["input_tokens"] += meta.get("promptTokenCount", 0)
                        USAGE["output_tokens"] += meta.get("candidatesTokenCount", 0) + meta.get("thoughtsTokenCount", 0)
                    return data["candidates"][0]["content"]
            except urllib.error.HTTPError as e:
                last = f"{model}: HTTP {e.code}"
                if e.code not in (429, 500, 503):
                    break
            except (urllib.error.URLError, TimeoutError, KeyError, IndexError) as e:
                last = f"{model}: {type(e).__name__}"
            time.sleep(min(30, 4 * 2 ** k))  # 4, 8, 16, 30 s: free-tier 429s need room
    raise LLMError(f"تعذر الوصول إلى النموذج اللغوي ({last})")
