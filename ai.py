"""Private, operator-configured model connections. No automatic provider fallback."""
import json
import os
import re
from http.client import HTTPConnection, HTTPSConnection, HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from editing import require

CONFIG = Path.home() / ".config" / "keyframe-editing" / "ai.json"
# Display name, API root and optional environment key.
PROVIDERS = {
    "openai": ("OpenAI", "https://api.openai.com/v1", "OPENAI_API_KEY"),
    "claude": ("Anthropic Claude", "https://api.anthropic.com/v1", "ANTHROPIC_API_KEY"),
    "gemini": ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta", "GEMINI_API_KEY"),
    "ollama": ("Ollama", "http://127.0.0.1:11434", None),
    "compatible": ("OpenAI-compatible server", "http://127.0.0.1:1234/v1", None),
}
CUSTOM = ("ollama", "compatible")


def load():
    if not CONFIG.exists():
        model = os.environ.get("KEYFRAME_MODEL")
        return dict(enabled=bool(model), provider="ollama",
                    profiles={"ollama": dict(model=model)} if model else {})
    require(not CONFIG.is_symlink() and not CONFIG.stat().st_mode & 0o077,
            "AI settings must be a private file with permissions 600")
    data = json.loads(CONFIG.read_text())
    require(type(data["enabled"]) is bool and data["provider"] in PROVIDERS
            and isinstance(data["profiles"], dict), "Invalid AI settings")
    return data


def save(data):
    CONFIG.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with NamedTemporaryFile(mode="w", dir=CONFIG.parent, delete=False) as f:
        path = Path(f.name)
        try:
            json.dump(data, f, indent=2)
            f.close()
            path.replace(CONFIG)
        finally:
            path.unlink(missing_ok=True)


def endpoint(provider, root):
    url = urlsplit(root)
    require(url.hostname and url.username is None and not url.query and not url.fragment
            and (url.scheme == "https" or (url.scheme == "http" and url.hostname in
                 ("localhost", "127.0.0.1", "::1"))) and (url.port is None or url.port > 0),
            "Use an HTTPS API root or a loopback HTTP server without credentials or query parameters")
    require(provider in CUSTOM or root == PROVIDERS[provider][1], "Invalid provider address")
    return url


def connection(data):
    provider = data["provider"]
    _, default, env = PROVIDERS[provider]
    profile = data["profiles"].get(provider, {})
    model = profile.get("model", "")
    require(isinstance(model, str) and 0 < len(model) <= 200 and model.isprintable(), "Configure a model ID")
    if provider == "gemini":
        require(re.fullmatch(r"[\w.-]+", model), "Enter the Gemini model ID without models/")
    root = profile.get("root", default)
    endpoint(provider, root)
    key = profile.get("key") or (os.getenv(env) if env else "")
    require(key or provider in CUSTOM, f"Enter a key or set {env}")
    require(key.isascii() and key.isprintable() and not any(c.isspace() for c in key) if key else True,
            "Invalid API key")
    return provider, root, model, key


def status(data):
    if not data["enabled"]:
        return None
    provider, root, model, _ = connection(data)
    return dict(provider=PROVIDERS[provider][0], model=model, root=root)


def ask(data, task, payload):
    require(data["enabled"], "AI is disabled in Python AI settings")
    provider, root, model, key = connection(data)
    url = endpoint(provider, root)
    headers = {"Content-Type": "application/json"}
    text = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    task += " Return a single valid JSON object without prose or Markdown."
    if provider == "claude":
        path = "/messages"
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
        body = dict(model=model, max_tokens=4096, system=task, messages=[dict(role="user", content=text)])
    elif provider == "gemini":
        path = f"/models/{model}:generateContent"
        headers["x-goog-api-key"] = key
        body = dict(systemInstruction=dict(parts=[dict(text=task)]),
                    contents=[dict(role="user", parts=[dict(text=text)])],
                    generationConfig=dict(responseMimeType="application/json"))
    else:
        if key:
            headers["Authorization"] = "Bearer " + key
        body = dict(model=model, stream=False, messages=[
            dict(role="system", content=task), dict(role="user", content=text)])
        path = "/chat/completions"
        if provider == "ollama":
            path = "/api/chat"
            body["format"] = "json"
        elif provider == "openai":
            body.update(response_format=dict(type="json_object"), store=False)

    client = HTTPSConnection if url.scheme == "https" else HTTPConnection
    conn = client(url.hostname, url.port, timeout=90)
    try:
        conn.request("POST", url.path.rstrip("/") + path, json.dumps(body), headers)
        response = conn.getresponse()
        require(response.status == 200, f"AI returned HTTP {response.status}. Check key, model, API root and quota")
        result = json.loads(response.read(1048576))
        if provider == "claude":
            raw = "".join(p["text"] for p in result["content"] if p["type"] == "text")
        elif provider == "gemini":
            raw = "".join(p.get("text", "") for p in result["candidates"][0]["content"]["parts"]
                          if not p.get("thought"))
        elif provider == "ollama":
            raw = result["message"]["content"]
        else:
            raw = result["choices"][0]["message"]["content"]
        answer = json.loads(raw.strip().removeprefix("```json").removesuffix("```"))
        require(isinstance(answer, dict), "Expected an AI JSON object")
        return answer
    except (OSError, HTTPException):
        raise ValueError("AI connection failed. Check the server, network and timeout") from None
    except (KeyError, TypeError, AttributeError, IndexError, json.JSONDecodeError, UnicodeError):
        raise ValueError("AI response was missing or invalid JSON") from None
    finally:
        conn.close()
