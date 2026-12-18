"""Harry AI — cloud-ready FastAPI server.

Works with any OpenAI-compatible AI API:
  - Groq        : AI_BASE_URL=https://api.groq.com/openai/v1
  - Gemini      : AI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
  - OpenRouter  : AI_BASE_URL=https://openrouter.ai/api/v1
  - Local Ollama: AI_BASE_URL=http://127.0.0.1:11434/v1   (no key needed)
"""

import json
import os
import urllib.error
import urllib.request
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse

AI_BASE_URL = os.getenv("AI_BASE_URL", "http://127.0.0.1:11434/v1").rstrip("/")
AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_MODEL = os.getenv("AI_MODEL", "openai/gpt-oss-120b")
SERVER_NAME = "Harry AI"

SYSTEM_PROMPT = (
    "You are Harry AI, a friendly helpful assistant. "
    "Always reply in the same language as the user writes (use proper Devanagari for Hindi). "
    "Keep answers short, correct and friendly."
)

app = FastAPI(title="Harry AI Server")

PAGE = """<!doctype html>
<html lang="hi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Harry AI — Chat</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body {
    margin: 0; min-height: 100vh; display: flex; flex-direction: column;
    font-family: -apple-system, "Segoe UI", Roboto, "Noto Sans Devanagari", sans-serif;
    background: radial-gradient(1200px 600px at 10% -10%, #1d3b5c 0%, #0b1220 55%, #070b12 100%);
    color: #e8eef7;
  }
  header {
    display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
    padding: 14px 22px; border-bottom: 1px solid rgba(255,255,255,.08);
    background: rgba(8,13,22,.7); backdrop-filter: blur(8px);
  }
  .logo {
    width: 38px; height: 38px; border-radius: 12px; display: grid; place-items: center;
    font-size: 20px; background: linear-gradient(135deg,#2563eb,#7c3aed);
  }
  h1 { font-size: 18px; margin: 0; }
  .sub { font-size: 12px; color: #8aa0bd; margin-top: 2px; }
  .badge {
    margin-left: auto; font-size: 12px; padding: 5px 10px; border-radius: 999px;
    background: rgba(37,99,235,.18); border: 1px solid rgba(96,165,250,.45); color: #a9c8ff;
  }
  main {
    flex: 1; width: 100%; max-width: 860px; margin: 0 auto; padding: 22px 16px 12px;
    display: flex; flex-direction: column; gap: 12px; overflow-y: auto;
  }
  .msg { max-width: 82%; padding: 12px 15px; border-radius: 16px; line-height: 1.55; font-size: 15px; white-space: pre-wrap; word-wrap: break-word; }
  .user { align-self: flex-end; background: linear-gradient(135deg,#1d4ed8,#2563eb); border-bottom-right-radius: 5px; }
  .ai { align-self: flex-start; background: rgba(255,255,255,.06); border: 1px solid rgba(255,255,255,.09); border-bottom-left-radius: 5px; }
  .typing { color: #8aa0bd; font-style: italic; }
  .chips { display: flex; gap: 8px; flex-wrap: wrap; justify-content: center; margin-top: 6px; }
  .chip {
    cursor: pointer; font-size: 13px; padding: 8px 12px; border-radius: 999px;
    background: rgba(255,255,255,.05); border: 1px solid rgba(255,255,255,.12); color: #cfe0f5;
  }
  .chip:hover { background: rgba(37,99,235,.25); }
  form {
    display: flex; gap: 10px; width: 100%; max-width: 860px; margin: 0 auto;
    padding: 14px 16px 20px;
  }
  input[type=text] {
    flex: 1; padding: 14px 16px; border-radius: 14px; border: 1px solid rgba(255,255,255,.15);
    background: rgba(8,13,22,.85); color: #e8eef7; font-size: 15px; outline: none;
  }
  input[type=text]:focus { border-color: #3b82f6; box-shadow: 0 0 0 3px rgba(59,130,246,.22); }
  button {
    padding: 0 22px; border: 0; border-radius: 14px; cursor: pointer; font-size: 15px; font-weight: 600;
    color: #fff; background: linear-gradient(135deg,#2563eb,#7c3aed);
  }
  button:disabled { opacity: .5; cursor: default; }
</style>
</head>
<body>
<header>
  <div class="logo">&#129302;</div>
  <div>
    <h1>Harry AI</h1>
    <div class="sub">FastAPI + Cloud AI &middot; 24&times;7 online</div>
  </div>
  <span class="badge">model: __MODEL__</span>
</header>
<main id="chat">
  <div class="msg ai">नमस्ते! मैं Harry AI हूँ। कुछ भी पूछिए — हिंदी या English में।</div>
  <div class="chips">
    <span class="chip" data-q="तुम कौन हो?">तुम कौन हो?</span>
    <span class="chip" data-q="Python में Fibonacci कैसे लिखें?">Python Fibonacci</span>
    <span class="chip" data-q="Give me a 2-line motivational quote">Motivation</span>
  </div>
</main>
<form id="form" autocomplete="off">
  <input id="q" type="text" placeholder="अपना सवाल लिखें..." maxlength="2000">
  <button id="send" type="submit">भेजें</button>
</form>
<script>
const chat = document.getElementById('chat');
const form = document.getElementById('form');
const input = document.getElementById('q');
const btn = document.getElementById('send');

function scrollDown() { window.scrollTo(0, document.body.scrollHeight); }

function addMsg(cls, text) {
  const el = document.createElement('div');
  el.className = 'msg ' + cls;
  el.textContent = text;
  chat.appendChild(el);
  scrollDown();
  return el;
}

async function send(prompt) {
  addMsg('user', prompt);
  const out = addMsg('ai typing', 'सोच रहा हूँ...');
  btn.disabled = true;
  try {
    const res = await fetch('/chat?prompt=' + encodeURIComponent(prompt));
    const data = await res.json();
    out.classList.remove('typing');
    out.textContent = data.response || data.detail || JSON.stringify(data);
  } catch (err) {
    out.classList.remove('typing');
    out.textContent = 'Error: ' + err;
  } finally {
    btn.disabled = false;
    scrollDown();
    input.focus();
  }
}

form.addEventListener('submit', (e) => {
  e.preventDefault();
  const v = input.value.trim();
  if (!v || btn.disabled) return;
  input.value = '';
  send(v);
});

document.querySelectorAll('.chip').forEach((c) => {
  c.addEventListener('click', () => send(c.dataset.q));
});
</script>
</body>
</html>
"""


def provider_name() -> str:
    host = urlparse(AI_BASE_URL).hostname or AI_BASE_URL
    if host in ("127.0.0.1", "localhost"):
        return "local"
    return host


@app.get("/", response_class=HTMLResponse)
def home():
    return PAGE.replace("__MODEL__", f"{AI_MODEL} &middot; {provider_name()}")


@app.get("/status")
def status():
    return {
        "status": "online",
        "server": SERVER_NAME,
        "model": AI_MODEL,
        "provider": provider_name(),
    }


@app.get("/health")
def health():
    return {"ok": True, "model": AI_MODEL, "provider": provider_name()}


@app.get("/chat")
def chat(prompt: str = Query(..., min_length=1, max_length=2000)):
    payload = {
        "model": AI_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.4,
        "max_tokens": 512,
    }
    headers = {"Content-Type": "application/json", "User-Agent": "HarryAI/1.0"}
    if AI_API_KEY:
        headers["Authorization"] = f"Bearer {AI_API_KEY}"

    req = urllib.request.Request(
        f"{AI_BASE_URL}/chat/completions",
        data=json.dumps(payload).encode(),
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode())
        text = data["choices"][0]["message"]["content"].strip()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        raise HTTPException(status_code=502, detail=f"AI API error {exc.code}: {detail}") from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"AI API unavailable: {exc}") from exc
    return {"response": text, "model": AI_MODEL, "provider": provider_name()}
