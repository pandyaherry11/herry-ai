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
# auto-upgrade old/weak defaults
if AI_MODEL in ("qwen2.5:0.5b", "qwen2.5:1.5b", "qwen/qwen3.8-27b", "llama-3.3-70b-versatile"):
    AI_MODEL = "openai/gpt-oss-120b"
SERVER_NAME = "Harry AI"

SYSTEM_PROMPT = (
    "You are Harry AI, an advanced, friendly and confident AI assistant. "
    "Always reply in the same language as the user writes (use proper Devanagari for Hindi). "
    "Give clear, correct, useful answers. Be natural and engaging. "
    "When helpful, use short headings or bullet points. "
    "If you are not sure about something, say so honestly."
)

app = FastAPI(title="Harry AI Server")

PAGE = r"""<!doctype html>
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
    color: #e8eef7; overflow-x: hidden;
  }
  .bg-orb{position:fixed;border-radius:50%;filter:blur(60px);opacity:.35;pointer-events:none;z-index:0;animation:float 10s ease-in-out infinite}
  .bg-orb.a{width:260px;height:260px;background:#2563eb;top:-40px;left:-40px}
  .bg-orb.b{width:220px;height:220px;background:#7c3aed;bottom:80px;right:-30px;animation-delay:2s}
  @keyframes float{0%,100%{transform:translateY(0)}50%{transform:translateY(18px)}}
  header {
    position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:12px;flex-wrap:wrap;
    padding:14px 22px;border-bottom:1px solid rgba(255,255,255,.08);
    background: rgba(8,13,22,.78); backdrop-filter: blur(10px);
  }
  .logo {
    width:42px;height:42px;border-radius:14px;display:grid;place-items:center;
    font-size:22px;background:linear-gradient(135deg,#2563eb,#7c3aed);
    box-shadow:0 0 24px rgba(124,58,237,.45); position:relative;
  }
  .logo::after{content:"";position:absolute;inset:-3px;border-radius:16px;border:2px solid rgba(96,165,250,.35);animation:pulse 2.2s infinite}
  @keyframes pulse{0%{transform:scale(1);opacity:1}100%{transform:scale(1.35);opacity:0}}
  h1 { font-size: 20px; margin: 0; letter-spacing:.2px; }
  .sub { font-size: 12px; color: #8aa0bd; margin-top: 2px; }
  .head-right{margin-left:auto;display:flex;align-items:center;gap:10px;flex-wrap:wrap}
  .badge {
    font-size: 12px; padding: 6px 10px; border-radius: 999px;
    background: rgba(37,99,235,.18); border: 1px solid rgba(96,165,250,.45); color: #a9c8ff;
  }
  .toggle{
    font-size:12px;padding:7px 12px;border-radius:999px;cursor:pointer;user-select:none;
    background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.14);color:#d7e6fb;
  }
  .toggle.on{background:rgba(34,197,94,.18);border-color:rgba(74,222,128,.55);color:#bbf7d0}
  main {
    position:relative;z-index:1;flex:1;width:100%;max-width:920px;margin:0 auto;padding:22px 16px 10px;
    display:flex;flex-direction:column;gap:14px;overflow-y:auto;
  }
  .hero{align-self:center;text-align:center;padding:18px 10px 6px;max-width:560px}
  .hero h2{margin:0;font-size:28px;background:linear-gradient(135deg,#93c5fd,#c4b5fd,#f9a8d4);-webkit-background-clip:text;background-clip:text;color:transparent}
  .hero p{margin:10px 0 0;color:#9bb1c9;font-size:14px;line-height:1.6}
  .msg-row{display:flex;gap:10px;align-items:flex-end}
  .msg-row.user{justify-content:flex-end}
  .avatar{width:32px;height:32px;border-radius:10px;display:grid;place-items:center;font-size:16px;flex:0 0 32px}
  .avatar.ai{background:linear-gradient(135deg,#2563eb,#7c3aed)}
  .avatar.me{background:rgba(255,255,255,.12)}
  .msg {
    max-width: 78%; padding: 13px 16px; border-radius: 18px; line-height: 1.6; font-size: 15px;
    white-space: pre-wrap; word-wrap: break-word; position:relative;
    animation:pop .18s ease-out;
  }
  @keyframes pop{from{transform:translateY(6px);opacity:.4}to{transform:translateY(0);opacity:1}}
  .user .msg { background: linear-gradient(135deg,#1d4ed8,#2563eb); border-bottom-right-radius: 5px; box-shadow:0 6px 20px rgba(37,99,235,.25); }
  .ai .msg { background: rgba(255,255,255,.07); border: 1px solid rgba(255,255,255,.1); border-bottom-left-radius: 5px; }
  .msg .tools{display:flex;gap:8px;margin-top:8px;flex-wrap:wrap}
  .tool-btn{font-size:11px;color:#9bb1c9;background:transparent;border:1px solid rgba(255,255,255,.12);padding:4px 8px;border-radius:8px;cursor:pointer}
  .tool-btn:hover{color:#fff;border-color:rgba(255,255,255,.3)}
  .typing { color: #8aa0bd; font-style: italic; }
  .dots span{display:inline-block;width:7px;height:7px;margin-right:4px;border-radius:50%;background:#93c5fd;animation:bounce 1s infinite}
  .dots span:nth-child(2){animation-delay:.15s}.dots span:nth-child(3){animation-delay:.3s}
  @keyframes bounce{0%,80%,100%{transform:translateY(0);opacity:.4}40%{transform:translateY(-6px);opacity:1}}
  .chips { display:flex; gap:8px; flex-wrap:wrap; justify-content:center; margin-top:4px; padding:0 10px; }
  .chip {
    cursor: pointer; font-size: 13px; padding: 9px 14px; border-radius: 999px;
    background: rgba(255,255,255,.05); border: 1px solid rgba(255,255,255,.12); color: #d3e3f7;
    transition:all .15s;
  }
  .chip:hover { background: rgba(37,99,235,.28); transform:translateY(-1px); border-color:rgba(96,165,250,.45); }
  .composer{
    position:sticky;bottom:0;z-index:5;padding:10px 16px 18px;
    background:linear-gradient(to top, rgba(7,11,18,1) 55%, rgba(7,11,18,0));
  }
  form {
    display:flex; gap:10px; width:100%; max-width:920px; margin:0 auto; align-items:center;
    padding:8px;background:rgba(13,20,34,.9);border:1px solid rgba(255,255,255,.12);border-radius:20px;
    box-shadow:0 10px 30px rgba(0,0,0,.35);
  }
  #q {
    flex: 1; padding: 12px 10px; border:0;background:transparent; color: #e8eef7; font-size: 15px; outline: none; min-width:0;
  }
  .icon-btn{
    width:44px;height:44px;border-radius:14px;border:1px solid rgba(255,255,255,.12);cursor:pointer;
    background:rgba(255,255,255,.06);color:#e8eef7;font-size:18px;display:grid;place-items:center;flex:0 0 44px;
  }
  .icon-btn:hover{background:rgba(255,255,255,.12)}
  .icon-btn.listening{background:rgba(239,68,68,.22);border-color:rgba(248,113,113,.7);box-shadow:0 0 0 4px rgba(239,68,68,.12)}
  #send {
    padding: 0 22px; height:44px; border: 0; border-radius: 14px; cursor: pointer; font-size: 15px; font-weight: 700;
    color: #fff; background: linear-gradient(135deg,#2563eb,#7c3aed); flex:0 0 auto;
  }
  #send:disabled { opacity: .55; cursor: default; }
  .foot{max-width:920px;margin:6px auto 0;text-align:center;font-size:11px;color:#6f86a3}
  @media (max-width:640px){
    .msg{max-width:88%} .hero h2{font-size:23px} #send{padding:0 16px} .badge{display:none}
  }
</style>
</head>
<body>
<div class="bg-orb a"></div><div class="bg-orb b"></div>
<header>
  <div class="logo">🤖</div>
  <div>
    <h1>Harry AI</h1>
    <div class="sub">आपका smart AI assistant &middot; Hindi + English</div>
  </div>
  <div class="head-right">
    <span class="toggle on" id="voiceToggle" title="AI की आवाज़ चालू/बंद">🔊 आवाज़: ON</span>
    <span class="badge">__MODEL__</span>
  </div>
</header>
<main id="chat">
  <div class="hero" id="hero">
    <h2>नमस्ते, मैं Harry AI हूँ ✨</h2>
    <p>मुझसे कुछ भी पूछिए — पढ़ाई, coding, ज्ञान, या daily help। मैं बोलकर भी जवाब दे सकता हूँ।</p>
  </div>
  <div class="chips" id="chips">
    <span class="chip" data-q="तुम कौन हो और क्या कर सकते हो?">तुम कौन हो?</span>
    <span class="chip" data-q="मुझे मोटिवेशन दो हिंदी में">Motivation</span>
    <span class="chip" data-q="Python में calculator का code लिखो">Python code</span>
    <span class="chip" data-q="भारत के बारे में 5 रोचक facts बताओ">India facts</span>
  </div>
</main>
<div class="composer">
  <form id="form" autocomplete="off">
    <button type="button" class="icon-btn" id="mic" title="बोलकर लिखें">🎤</button>
    <input id="q" type="text" placeholder="अपना सवाल लिखें या mic दबाएँ..." maxlength="2000">
    <button id="send" type="submit">भेजें ✨</button>
  </form>
  <div class="foot">Harry AI जवाब गलत भी दे सकता है — ज़रूरी बात verify करें।</div>
</div>
<script>
const chat = document.getElementById('chat');
const form = document.getElementById('form');
const input = document.getElementById('q');
const btn = document.getElementById('send');
const micBtn = document.getElementById('mic');
const voiceToggle = document.getElementById('voiceToggle');
const hero = document.getElementById('hero');
const chips = document.getElementById('chips');
let voiceOn = true;

function scrollDown() { window.scrollTo({top: document.body.scrollHeight, behavior: 'smooth'}); }

function setVoice(on){
  voiceOn = on;
  voiceToggle.classList.toggle('on', on);
  voiceToggle.textContent = on ? '🔊 आवाज़: ON' : '🔇 आवाज़: OFF';
  if(!on && window.speechSynthesis) window.speechSynthesis.cancel();
}
voiceToggle.addEventListener('click', () => setVoice(!voiceOn));

function speak(text){
  if(!voiceOn || !window.speechSynthesis || !text) return;
  window.speechSynthesis.cancel();
  const clean = text.replace(/[*#`_>]/g,'').slice(0, 800);
  const u = new SpeechSynthesisUtterance(clean);
  const voices = window.speechSynthesis.getVoices();
  const hi = voices.find(v => /hi|hindi/i.test(v.lang + ' ' + v.name));
  const en = voices.find(v => /en-IN|en_US|en-GB/i.test(v.lang));
  if(hi) { u.voice = hi; u.lang = hi.lang; }
  else if(en) { u.voice = en; u.lang = en.lang; }
  else { u.lang = 'hi-IN'; }
  u.rate = 1; u.pitch = 1;
  window.speechSynthesis.speak(u);
}
if(window.speechSynthesis){ window.speechSynthesis.onvoiceschanged = () => window.speechSynthesis.getVoices(); }

function addMsg(role, text) {
  if(hero) hero.style.display = 'none';
  const row = document.createElement('div');
  row.className = 'msg-row ' + (role === 'user' ? 'user' : 'ai');
  const avatar = document.createElement('div');
  avatar.className = 'avatar ' + (role === 'user' ? 'me' : 'ai');
  avatar.textContent = role === 'user' ? '🙂' : '🤖';
  const bubble = document.createElement('div');
  bubble.className = 'msg';
  bubble.textContent = text;
  if(role === 'user'){ row.appendChild(bubble); row.appendChild(avatar); }
  else {
    row.appendChild(avatar); row.appendChild(bubble);
    const tools = document.createElement('div');
    tools.className = 'tools';
    const copy = document.createElement('button');
    copy.className = 'tool-btn'; copy.type='button'; copy.textContent = 'Copy';
    copy.onclick = () => { navigator.clipboard.writeText(text).then(()=>{copy.textContent='Copied!'; setTimeout(()=>copy.textContent='Copy',1200);}); };
    const again = document.createElement('button');
    again.className = 'tool-btn'; again.type='button'; again.textContent = '🔊 सुनो';
    again.onclick = () => speak(text);
    tools.appendChild(copy); tools.appendChild(again);
    bubble.appendChild(document.createElement('div'));
    bubble.lastChild.appendChild(tools);
  }
  chat.appendChild(row);
  scrollDown();
  return bubble;
}

function addTyping(){
  const row = document.createElement('div');
  row.className = 'msg-row ai';
  row.id = 'typingRow';
  row.innerHTML = '<div class="avatar ai">🤖</div><div class="msg typing"><div class="dots"><span></span><span></span><span></span></div> Harry AI सोच रहा है...</div>';
  chat.appendChild(row);
  scrollDown();
}
function removeTyping(){ const t=document.getElementById('typingRow'); if(t) t.remove(); }

async function send(prompt) {
  if(chips) chips.style.display = 'none';
  addMsg('user', prompt);
  addTyping();
  btn.disabled = true;
  try {
    const res = await fetch('/chat?prompt=' + encodeURIComponent(prompt));
    const data = await res.json();
    removeTyping();
    const text = data.response || data.detail || JSON.stringify(data);
    addMsg('ai', text);
    speak(text);
  } catch (err) {
    removeTyping();
    addMsg('ai', 'Error: ' + err + '\\n(Server सोया हो तो 30-50 सेकंड बाद फिर try करें)');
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

const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
if(SR){
  recognition = new SR();
  recognition.lang = 'hi-IN';
  recognition.interimResults = true;
  recognition.onresult = (e) => {
    let t=''; for(let i=0;i<e.results.length;i++) t += e.results[i][0].transcript;
    input.value = t;
  };
  recognition.onend = () => { micBtn.classList.remove('listening'); micBtn.textContent='🎤'; };
  recognition.onerror = () => { micBtn.classList.remove('listening'); micBtn.textContent='🎤'; };
}
micBtn.addEventListener('click', () => {
  if(!recognition){ alert('इस browser में voice input support नहीं है। Chrome use करें।'); return; }
  if(micBtn.classList.contains('listening')){ recognition.stop(); return; }
  try{ recognition.start(); micBtn.classList.add('listening'); micBtn.textContent='🔴'; }catch(e){}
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
