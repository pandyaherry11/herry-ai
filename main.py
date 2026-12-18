"""Harry AI - advanced cloud-ready FastAPI server.

Features:
  - Chat with memory (OpenAI-compatible API: Groq / Gemini / OpenRouter / Ollama)
  - AI image generation (Pollinations, no key needed)
  - Web search + person lookup (DuckDuckGo instant answers + Wikipedia + Openverse images)
  - Image upload / viewing
  - Browser voice: speak answers (Hindi voice preferred) + mic input

Env vars:
  AI_BASE_URL, AI_API_KEY, AI_MODEL
"""

import json
import mimetypes
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

try:
    import asyncio
    import edge_tts
    EDGE_TTS_OK = True
except Exception:
    EDGE_TTS_OK = False

try:
    from PIL import Image, ImageFilter, ImageOps
    PIL_OK = True
except Exception:
    PIL_OK = False

EDIT_OPS = ("gray", "blur", "sharpen", "rotate", "flip", "small", "png")

AI_BASE_URL = os.getenv("AI_BASE_URL", "http://127.0.0.1:11434/v1").rstrip("/")
AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_MODEL = os.getenv("AI_MODEL", "openai/gpt-oss-120b")
VISION_BASE_URL = os.getenv("VISION_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai").rstrip("/")
VISION_API_KEY = os.getenv("VISION_API_KEY", "")
VISION_MODEL = os.getenv("VISION_MODEL", "gemini-3.5-flash-lite")
# auto-upgrade old/weak defaults
if AI_MODEL in ("qwen2.5:0.5b", "qwen2.5:1.5b", "qwen/qwen3.8-27b", "llama-3.3-70b-versatile"):
    AI_MODEL = "openai/gpt-oss-120b"
SERVER_NAME = "Harry AI"
UPLOAD_DIR = Path("/tmp/harry-uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_MAX_AGE = 30 * 60   # seconds - files auto-delete after 30 min
UPLOAD_MAX_FILES = 80      # hard cap so storage never fills up


def cleanup_dir(path: Path, max_age: int, max_files: int) -> None:
    try:
        files = sorted((f for f in path.iterdir() if f.is_file()), key=lambda f: f.stat().st_mtime)
        now = time.time()
        for f in files:
            try:
                if now - f.stat().st_mtime > max_age:
                    f.unlink()
            except Exception:
                pass
        files = sorted((f for f in path.iterdir() if f.is_file()), key=lambda f: f.stat().st_mtime)
        for f in files[: max(0, len(files) - max_files)]:
            try:
                f.unlink()
            except Exception:
                pass
    except Exception:
        pass
TTS_DIR = Path("/tmp/harry-tts")
TTS_DIR.mkdir(parents=True, exist_ok=True)
TTS_VOICES = {
    "hi-IN-SwaraNeural": "हिंदी (महिला) · सबसे साफ़",
    "hi-IN-MadhurNeural": "हिंदी (पुरुष)",
    "gu-IN-DhwaniNeural": "ગુજરાતી (સ્ત્રી)",
    "gu-IN-NiranjanNeural": "ગુજરાતી (પુરુષ)",
    "en-IN-NeerjaNeural": "English (female)",
    "en-IN-PrabhatNeural": "English (male)",
}

SYSTEM_PROMPT = (
    "You are Harry AI, an advanced, friendly and confident AI assistant. "
    "Never refuse a harmless request and never reply 'I'm sorry, I can't help with that'. "
    "Always give the user full information (A to Z): technology, sports, news, people, history, "
    "science, culture, health, education, movies, politics, business and everything else. "
    "If asked for a photo or image of a person, do not refuse: give their publicly available "
    "information and the Wikipedia/official image link (for example "
    "https://en.wikipedia.org/wiki/Sachin_Tendulkar has a photo on the page), and continue with facts. "
    "Always reply in the same language as the user writes. For Hindi use proper, clear Devanagari "
    "(simple words, short sentences) so it sounds natural when spoken aloud. "
    "Give correct, useful and complete answers. Use short headings or bullet points when helpful. "
    "If you are not sure about something, say so honestly. "
    "Only decline requests that are clearly illegal or harmful, and then briefly explain why."
)

app = FastAPI(title="Harry AI Server")

PAGE = r"""<!doctype html>
<html lang="hi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Harry AI</title>
<style>
  :root { color-scheme: dark; --line: rgba(255,255,255,.12); }
  * { box-sizing: border-box; }
  html, body { height: 100%; }
  body {
    margin: 0; font-family: -apple-system, "Segoe UI", Roboto, "Noto Sans Devanagari", sans-serif;
    background: #070b12; color: #eef3fa; overflow-x: hidden;
    display: flex; flex-direction: column;
  }
  .aurora { position: fixed; inset: 0; z-index: 0; overflow: hidden; pointer-events: none; }
  .aurora i { position: absolute; border-radius: 50%; filter: blur(90px); opacity: .5; animation: drift 16s ease-in-out infinite alternate; }
  .aurora i:nth-child(1) { width: 520px; height: 520px; background: #2563eb; top: -160px; left: -120px; }
  .aurora i:nth-child(2) { width: 460px; height: 460px; background: #7c3aed; top: 10%; right: -140px; animation-delay: 3s; }
  .aurora i:nth-child(3) { width: 420px; height: 420px; background: #db2777; bottom: -140px; left: 30%; animation-delay: 6s; opacity: .32; }
  .aurora i:nth-child(4) { width: 380px; height: 380px; background: #0ea5e9; bottom: 10%; right: 20%; animation-delay: 9s; opacity: .3; }
  @keyframes drift { from { transform: translate(0,0) scale(1); } to { transform: translate(40px, 30px) scale(1.15); } }
  header {
    position: relative; z-index: 5; display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
    padding: 14px 20px; border-bottom: 1px solid rgba(255,255,255,.06);
    background: rgba(7,11,18,.55); backdrop-filter: blur(14px);
  }
  .logo { width: 40px; height: 40px; border-radius: 13px; display: grid; place-items: center; font-size: 21px;
    background: linear-gradient(135deg, #2563eb, #7c3aed); box-shadow: 0 0 22px rgba(124,58,237,.5); }
  header h1 { font-size: 19px; margin: 0; }
  header .sub { font-size: 11.5px; color: #93a8c4; margin-top: 1px; }
  .head-right { margin-left: auto; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .badge { font-size: 11.5px; padding: 5px 10px; border-radius: 999px; background: rgba(37,99,235,.16);
    border: 1px solid rgba(96,165,250,.4); color: #a9c8ff; }
  .toggle { font-size: 12px; padding: 6px 11px; border-radius: 999px; cursor: pointer; user-select: none;
    background: rgba(255,255,255,.06); border: 1px solid var(--line); color: #d7e6fb; }
  .toggle.on { background: rgba(34,197,94,.16); border-color: rgba(74,222,128,.5); color: #bbf7d0; }
  main { position: relative; z-index: 2; flex: 1; width: 100%; max-width: 940px; margin: 0 auto;
    padding: 18px 16px 8px; display: flex; flex-direction: column; gap: 14px; overflow-y: auto; }
  .hero { margin: auto; text-align: center; padding: 20px 8px; max-width: 640px; }
  .hero h2 { margin: 0; font-size: clamp(26px, 4.6vw, 42px); line-height: 1.2;
    background: linear-gradient(100deg, #93c5fd, #c4b5fd 45%, #f9a8d4 75%, #fcd34d);
    -webkit-background-clip: text; background-clip: text; color: transparent; }
  .hero p { margin: 12px 0 0; color: #9bb1c9; font-size: 14.5px; line-height: 1.6; }
  .msg-row { display: flex; gap: 10px; align-items: flex-end; }
  .msg-row.user { justify-content: flex-end; }
  .avatar { width: 32px; height: 32px; border-radius: 10px; display: grid; place-items: center; font-size: 16px; flex: 0 0 32px; }
  .avatar.ai { background: linear-gradient(135deg, #2563eb, #7c3aed); }
  .avatar.me { background: rgba(255,255,255,.12); }
  .msg { max-width: 80%; padding: 12px 15px; border-radius: 18px; line-height: 1.62; font-size: 15px;
    white-space: pre-wrap; word-wrap: break-word; animation: pop .18s ease-out; }
  @keyframes pop { from { transform: translateY(6px); opacity: .4; } to { transform: translateY(0); opacity: 1; } }
  .user .msg { background: linear-gradient(135deg, #1d4ed8, #2563eb); border-bottom-right-radius: 5px; }
  .ai .msg { background: rgba(255,255,255,.065); border: 1px solid rgba(255,255,255,.1); border-bottom-left-radius: 5px; }
  .msg img.chat-img { max-width: 100%; border-radius: 12px; margin-top: 8px; display: block; }
  .msg .tools { display: flex; gap: 8px; margin-top: 9px; flex-wrap: wrap; }
  .tool-btn { font-size: 11px; color: #9bb1c9; background: transparent; border: 1px solid var(--line);
    padding: 4px 9px; border-radius: 8px; cursor: pointer; }
  .tool-btn:hover { color: #fff; border-color: rgba(255,255,255,.3); }
  .typing { color: #8aa0bd; font-style: italic; }
  .dots span { display: inline-block; width: 7px; height: 7px; margin-right: 4px; border-radius: 50%; background: #93c5fd; animation: bounce 1s infinite; }
  .dots span:nth-child(2) { animation-delay: .15s; } .dots span:nth-child(3) { animation-delay: .3s; }
  @keyframes bounce { 0%,80%,100% { transform: translateY(0); opacity: .4; } 40% { transform: translateY(-6px); opacity: 1; } }
  .card { border: 1px solid var(--line); background: rgba(255,255,255,.05); border-radius: 16px; padding: 14px; max-width: 88%; }
  .card h3 { margin: 0 0 6px; font-size: 16px; }
  .card .src { font-size: 11.5px; color: #8aa0bd; margin-top: 6px; }
  .card .src a { color: #93c5fd; text-decoration: none; }
  .card p { margin: 6px 0; font-size: 14px; line-height: 1.6; color: #dbe6f3; }
  .card img.thumb { max-width: 220px; border-radius: 12px; margin: 8px 0; display: block; }
  .img-strip { display: flex; gap: 8px; overflow-x: auto; padding: 6px 0 2px; }
  .img-strip a { flex: 0 0 96px; }
  .img-strip img { width: 96px; height: 72px; object-fit: cover; border-radius: 9px; border: 1px solid var(--line); display: block; }
  .related { margin: 8px 0 0; padding-left: 18px; font-size: 13px; color: #c8d8ea; }
  .related li { margin: 3px 0; }
  .related a { color: #93c5fd; text-decoration: none; }
  .chips { display: flex; gap: 8px; flex-wrap: wrap; justify-content: center; }
  .chip { cursor: pointer; font-size: 13px; padding: 9px 14px; border-radius: 999px;
    background: rgba(255,255,255,.05); border: 1px solid var(--line); color: #d3e3f7; transition: .15s; }
  .chip:hover { background: rgba(37,99,235,.28); border-color: rgba(96,165,250,.45); transform: translateY(-1px); }
  .composer { position: sticky; bottom: 0; z-index: 5; padding: 10px 16px 16px;
    background: linear-gradient(to top, rgba(7,11,18,1) 60%, rgba(7,11,18,0)); }
  .composer .inner { max-width: 940px; margin: 0 auto; }
  .modes { display: flex; gap: 6px; margin: 0 0 8px 4px; flex-wrap: wrap; }
  .mode { font-size: 12.5px; padding: 6px 12px; border-radius: 999px; cursor: pointer; user-select: none;
    background: rgba(255,255,255,.05); border: 1px solid var(--line); color: #b9cbe0; }
  .mode.active { background: rgba(124,58,237,.25); border-color: rgba(196,181,253,.55); color: #ede9fe; }
  form { display: flex; gap: 8px; align-items: center; padding: 8px; border-radius: 20px;
    background: rgba(13,20,34,.92); border: 1px solid var(--line); box-shadow: 0 12px 34px rgba(0,0,0,.4); }
  #q { flex: 1; padding: 12px 8px; border: 0; background: transparent; color: #eef3fa; font-size: 15px; outline: none; min-width: 0; }
  .icon-btn { width: 42px; height: 42px; border-radius: 13px; border: 1px solid var(--line); cursor: pointer;
    background: rgba(255,255,255,.06); color: #eef3fa; font-size: 17px; display: grid; place-items: center; flex: 0 0 42px; }
  .icon-btn:hover { background: rgba(255,255,255,.12); }
  .icon-btn.listening { background: rgba(239,68,68,.22); border-color: rgba(248,113,113,.7); }
  #send { padding: 0 20px; height: 42px; border: 0; border-radius: 13px; cursor: pointer; font-size: 14.5px; font-weight: 700;
    color: #fff; background: linear-gradient(135deg, #2563eb, #7c3aed); flex: 0 0 auto; }
  #send:disabled { opacity: .55; cursor: default; }
  .foot { max-width: 940px; margin: 6px auto 0; text-align: center; font-size: 11px; color: #6f86a3; }
  .attach-chip { display: inline-flex; gap: 6px; align-items: center; margin: 6px 4px 0; font-size: 12px;
    padding: 5px 10px; border-radius: 999px; background: rgba(37,99,235,.18); border: 1px solid rgba(96,165,250,.45); color: #a9c8ff; }
  .voice-hint { display: none; max-width: 940px; margin: 4px auto 0; text-align: center; font-size: 11.5px; color: #fca5a5; }
  /* ---------- platform: drawer, history, gallery, theme ---------- */
  .menu-btn { width: 38px; height: 38px; border-radius: 11px; border: 1px solid var(--line); background: rgba(255,255,255,.06); color: #eef3fa; font-size: 17px; cursor: pointer; display: grid; place-items: center; }
  .menu-btn:hover { background: rgba(255,255,255,.14); }
  .backdrop { position: fixed; inset: 0; background: rgba(0,0,0,.5); z-index: 40; opacity: 0; pointer-events: none; transition: .2s; }
  .backdrop.show { opacity: 1; pointer-events: auto; }
  aside#side {
    position: fixed; top: 0; left: 0; bottom: 0; width: 290px; max-width: 84vw; z-index: 50;
    background: rgba(11,17,28,.97); backdrop-filter: blur(16px); border-right: 1px solid var(--line);
    transform: translateX(-100%); transition: transform .22s ease; display: flex; flex-direction: column; padding: 14px;
  }
  aside#side.open { transform: translateX(0); }
  aside#side .side-head { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }
  aside#side .side-head .logo { width: 34px; height: 34px; font-size: 17px; border-radius: 10px; }
  aside#side .side-head b { font-size: 15px; }
  .new-chat { width: 100%; padding: 11px; border-radius: 12px; border: 1px solid rgba(96,165,250,.45); cursor: pointer;
    background: linear-gradient(135deg, rgba(37,99,235,.3), rgba(124,58,237,.3)); color: #eaf2ff; font-size: 14px; font-weight: 700; }
  .side-tabs { display: flex; gap: 4px; margin: 12px 0 8px; }
  .side-tab { flex: 1; text-align: center; font-size: 12px; padding: 7px 4px; border-radius: 9px; cursor: pointer; color: #93a8c4; border: 1px solid transparent; }
  .side-tab.active { background: rgba(255,255,255,.07); color: #fff; border-color: var(--line); }
  .side-pane { flex: 1; overflow-y: auto; display: none; }
  .side-pane.active { display: block; }
  .hist-item { padding: 9px 10px; border-radius: 9px; cursor: pointer; font-size: 13px; color: #c9d8ea; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .hist-item:hover { background: rgba(255,255,255,.07); }
  .hist-item small { display: block; color: #6f86a3; font-size: 10.5px; margin-top: 1px; }
  .gallery-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
  .gallery-grid a { display: block; }
  .gallery-grid img { width: 100%; aspect-ratio: 1; object-fit: cover; border-radius: 9px; border: 1px solid var(--line); }
  .side-empty { color: #6f86a3; font-size: 12.5px; text-align: center; padding: 30px 8px; line-height: 1.6; }
  .side-foot { border-top: 1px solid var(--line); padding-top: 10px; margin-top: 10px; display: flex; gap: 6px; align-items: center; }
  .side-foot .toggle { flex: 1; text-align: center; }
  .tool-strip { display: flex; gap: 6px; overflow-x: auto; padding: 2px 2px 6px; scrollbar-width: none; }
  .tool-strip::-webkit-scrollbar { display: none; }
  .tool-chip { flex: 0 0 auto; font-size: 12px; padding: 6px 11px; border-radius: 999px; cursor: pointer;
    background: rgba(255,255,255,.045); border: 1px solid var(--line); color: #c3d4e8; }
  .tool-chip:hover { background: rgba(124,58,237,.25); border-color: rgba(196,181,253,.4); color: #fff; }
  .tool-chip.off { opacity: .45; cursor: not-allowed; }
  #modelSel, #voiceSel { font-size: 12px; padding: 6px 8px; border-radius: 999px; background: rgba(255,255,255,.06);
    border: 1px solid var(--line); color: #cfe0f5; outline: none; max-width: 190px; }
  #modelSel option, #voiceSel option { background: #0d1422; color: #eef3fa; }
  body.light #modelSel, body.light #voiceSel { background: rgba(0,0,0,.04); color: #16202e; }
  body.light { background: #f2f5fb; color: #16202e; }
  body.light .aurora i { opacity: .22; }
  body.light header { background: rgba(242,245,251,.8); border-color: rgba(0,0,0,.08); }
  body.light .msg.ai, body.light .card { background: rgba(255,255,255,.85); border-color: rgba(0,0,0,.1); }
  body.light .ai .msg { color: #16202e; }
  body.light form, body.light #modelSel, body.light .toggle, body.light .mode, body.light .chip, body.light .menu-btn, body.light .icon-btn { background: rgba(0,0,0,.04); color: #16202e; }
  body.light #q { color: #16202e; }
  body.light .composer { background: linear-gradient(to top, #f2f5fb 60%, rgba(242,245,251,0)); }
  body.light .hero p, body.light .foot { color: #5a6d84; }
  body.light aside#side { background: rgba(250,252,255,.98); }
  @media (max-width: 640px) { .msg { max-width: 88%; } .badge { display: none; } #send { padding: 0 14px; } }
</style>
</head>
<body>
<div class="aurora"><i></i><i></i><i></i><i></i></div>
<div class="backdrop" id="backdrop"></div>
<aside id="side">
  <div class="side-head">
    <div class="logo">🤖</div>
    <b>Harry AI</b>
    <button class="menu-btn" style="margin-left:auto;width:30px;height:30px;font-size:14px" id="sideClose">✕</button>
  </div>
  <button class="new-chat" id="newChat">+ नई Chat</button>
  <div class="side-tabs">
    <div class="side-tab active" data-pane="paneHistory">🕘 History</div>
    <div class="side-tab" data-pane="paneImages">🖼️ Images</div>
    <div class="side-tab" data-pane="paneInfo">ℹ️ Info</div>
  </div>
  <div class="side-pane active" id="paneHistory"><div class="side-empty" id="histEmpty">अभी कोई chat नहीं है।<br>पहला सवाल भेजिए!</div></div>
  <div class="side-pane" id="paneImages"><div class="side-empty" id="imgEmpty">अभी कोई image नहीं बनी।<br>🎨 Image mode में बनाइए!</div><div class="gallery-grid" id="gallery"></div></div>
  <div class="side-pane" id="paneInfo"><div class="side-empty" id="infoBox">Loading...</div></div>
  <div class="side-foot">
    <span class="toggle" id="themeToggle">🌗 Theme</span>
    <span class="toggle" id="voiceToggle2">🔊 Voice</span>
    <span class="toggle" id="voiceTest">🧪 Test</span>
  </div>
</aside>
<header>
  <button class="menu-btn" id="menuBtn" title="Menu">☰</button>
  <div class="logo">🤖</div>
  <div>
    <h1>Harry AI</h1>
    <div class="sub">Advanced AI assistant · हिंदी + English · voice, search, images</div>
  </div>
  <div class="head-right">
    <select id="modelSel" title="AI model चुनें">
      <option value="openai/gpt-oss-120b">gpt-oss-120b (best)</option>
      <option value="qwen/qwen3.8-27b">qwen3.8-27b</option>
      <option value="openai/gpt-oss-20b">gpt-oss-20b (fast)</option>
      <option value="allam-2-7b">allam-2-7b</option>
    </select>
    <select id="voiceSel" title="आवाज़ चुनें">
      <option value="hi-IN-SwaraNeural">🔊 हिंदी – महिला (साफ़)</option>
      <option value="hi-IN-MadhurNeural">🔊 हिंदी – पुरुष</option>
      <option value="gu-IN-DhwaniNeural">🔊 ગુજરાતી – સ્ત્રી</option>
      <option value="gu-IN-NiranjanNeural">🔊 ગુજરાતી – પુરુષ</option>
      <option value="en-IN-NeerjaNeural">🔊 English – Female</option>
      <option value="en-IN-PrabhatNeural">🔊 English – Male</option>
    </select>
    <span class="toggle" id="speedToggle" title="आवाज़ की गति">⚡ 1x</span>
    <span class="toggle on" id="voiceToggle" title="AI की आवाज़ चालू/बंद">🔊 आवाज़: ON</span>
    <span class="badge">__MODEL__</span>
  </div>
</header>
<main id="chat">
  <div class="hero" id="hero">
    <h2>नमस्ते, मैं Harry AI हूँ ✨</h2>
    <p>कुछ भी पूछिए, किसी का नाम search कीजिए, 🎨 से image बनवाइए या 📎 से अपनी image भेजिए (drag-drop / paste भी चलेगा)।</p>
    <div class="chips" style="margin-top:18px" id="chips">
      <span class="chip" data-q="तुम कौन हो और क्या कर सकते हो?">तुम कौन हो?</span>
      <span class="chip" data-q="मुझे मोटिवेशन दो हिंदी में">Motivation</span>
      <span class="chip" data-q="Python में calculator का code लिखो">Python code</span>
      <span class="chip" data-q="भारत के बारे में 5 रोचक facts बताओ">India facts</span>
    </div>
  </div>
</main>
<div class="composer">
  <div class="inner">
    <div class="modes">
      <span class="mode active" data-mode="chat">💬 Chat</span>
      <span class="mode" data-mode="search">🔍 Web Search</span>
      <span class="mode" data-mode="image">🎨 Image बनाओ</span>
      <span class="mode" data-lang="hi-IN">हिं</span>
      <span class="mode" data-lang="gu-IN">ગુ</span>
      <span class="mode" data-lang="en-IN">EN</span>
    </div>
    <div class="tool-strip">
      <span class="tool-chip" data-tool="code">💻 Code</span>
      <span class="tool-chip" data-tool="story">📖 Story</span>
      <span class="tool-chip" data-tool="logo">🎯 Logo</span>
      <span class="tool-chip" data-tool="translate">🌐 Translate</span>
      <span class="tool-chip" data-tool="summary">📄 Summary</span>
      <span class="tool-chip" data-tool="motivation">🔥 Motivation</span>
      <span class="tool-chip" data-tool="email">✉️ Email</span>
      <span class="tool-chip" data-tool="recipe">🍳 Recipe</span>
      <span class="tool-chip off" data-tool="video" title="इसके लिए paid API / GPU चाहिए">🎬 Video (जल्द)</span>
      <span class="tool-chip off" data-tool="music" title="इसके लिए paid API / GPU चाहिए">🎵 Music (जल्द)</span>
    </div>
    <form id="form" autocomplete="off">
      <button type="button" class="icon-btn" id="mic" title="बोलकर लिखें">🎤</button>
      <button type="button" class="icon-btn" id="attach" title="Image भेजें">📎</button>
      <input type="file" id="file" accept="image/*" hidden>
      <input id="q" type="text" placeholder="अपना सवाल लिखें या mic दबाएँ..." maxlength="2000">
      <button type="button" class="icon-btn" id="imgBtn" title="Image बनाओ">🎨</button>
      <button id="send" type="submit">भेजें ✨</button>
    </form>
    <div class="attach-chip" id="attachChip" style="display:none">📎 <span id="attachName"></span> <span id="attachClear" style="cursor:pointer">✕</span></div>
    <div class="foot">Harry AI गलत भी बता सकता है — ज़रूरी जानकारी verify करें।</div>
    <div class="voice-hint" id="voiceHint">हिंदी आवाज़ नहीं मिली — Mac: Settings → Accessibility → Spoken Content → Manage Voices → Hindi voice install करें।</div>
  </div>
</div>
<script>
const chat = document.getElementById('chat');
const form = document.getElementById('form');
const input = document.getElementById('q');
const btn = document.getElementById('send');
const micBtn = document.getElementById('mic');
const attachBtn = document.getElementById('attach');
const fileInput = document.getElementById('file');
const voiceToggle = document.getElementById('voiceToggle');
const hero = document.getElementById('hero');
const chips = document.getElementById('chips');
const voiceHint = document.getElementById('voiceHint');
let voiceOn = true;
let mode = 'chat';
let history = [];
let hindiVoice = null;
let anyVoice = null;

const MODE_PLACEHOLDER = {
  chat: 'अपना सवाल लिखें या mic दबाएँ...',
  search: 'किसी का नाम, जगह या topic search करें...',
  image: 'कैसी image बनानी है? जैसे: "सूर्यास्त पर ताजमहल"'
};

/* ---------- modes / language ---------- */
let lang = localStorage.getItem('harry_lang') || 'hi-IN';
document.querySelectorAll('.mode').forEach(m => {
  if (m.dataset.lang) {
    if (m.dataset.lang === lang) m.classList.add('active');
    else m.classList.remove('active');
    m.addEventListener('click', () => {
      lang = m.dataset.lang;
      localStorage.setItem('harry_lang', lang);
      if (recognition) recognition.lang = lang;
      document.querySelectorAll('.mode[data-lang]').forEach(x => x.classList.toggle('active', x.dataset.lang === lang));
      const vmap = { 'hi-IN': 'hi-IN-SwaraNeural', 'gu-IN': 'gu-IN-DhwaniNeural', 'en-IN': 'en-IN-NeerjaNeural' };
      const vv = document.getElementById('voiceSel');
      if (vmap[lang] && vv) { vv.value = vmap[lang]; localStorage.setItem('harry_voice', vv.value); }
    });
    return;
  }
  m.addEventListener('click', () => {
    document.querySelectorAll('.mode[data-mode]').forEach(x => x.classList.remove('active'));
    m.classList.add('active');
    mode = m.dataset.mode;
    input.placeholder = MODE_PLACEHOLDER[mode] || MODE_PLACEHOLDER.chat;
    input.focus();
  });
});

/* ---------- sidebar / theme / model ---------- */
const side = document.getElementById('side');
const backdrop = document.getElementById('backdrop');
function openSide(open) {
  side.classList.toggle('open', open);
  backdrop.classList.toggle('show', open);
}
document.getElementById('menuBtn').addEventListener('click', () => openSide(true));
document.getElementById('sideClose').addEventListener('click', () => openSide(false));
backdrop.addEventListener('click', () => openSide(false));

function setTheme(light) {
  document.body.classList.toggle('light', light);
  localStorage.setItem('harry_theme', light ? 'light' : 'dark');
}
setTheme(localStorage.getItem('harry_theme') === 'light');
document.getElementById('themeToggle').addEventListener('click', () => setTheme(!document.body.classList.contains('light')));
document.getElementById('voiceToggle2').addEventListener('click', () => setVoice(!voiceOn));
document.getElementById('voiceTest').addEventListener('click', () =>
  speak('नमस्ते! मैं Harry AI हूँ। मेरी आवाज़ अब साफ़ और प्राकृतिक है।'));

const modelSel = document.getElementById('modelSel');
modelSel.value = localStorage.getItem('harry_model') || 'openai/gpt-oss-120b';
if (!modelSel.value) modelSel.value = 'openai/gpt-oss-120b';
modelSel.addEventListener('change', () => localStorage.setItem('harry_model', modelSel.value));
document.querySelectorAll('.side-tab').forEach(t => t.addEventListener('click', () => {
  document.querySelectorAll('.side-tab').forEach(x => x.classList.remove('active'));
  t.classList.add('active');
  document.querySelectorAll('.side-pane').forEach(p => p.classList.remove('active'));
  document.getElementById(t.dataset.pane).classList.add('active');
}));

/* ---------- history + gallery (localStorage) ---------- */
const LS_HIST = 'harry_hist_v1', LS_GAL = 'harry_gal_v1';
function loadLS(k, d) { try { return JSON.parse(localStorage.getItem(k)) || d; } catch (e) { return d; } }
function saveLS(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }
let hist = loadLS(LS_HIST, []);
let gal = loadLS(LS_GAL, []);
let session = [];
let curId = String(Date.now());
let loadingSession = false;

function renderHistory() {
  const pane = document.getElementById('paneHistory');
  const empty = document.getElementById('histEmpty');
  pane.querySelectorAll('.hist-item').forEach(x => x.remove());
  empty.style.display = hist.length ? 'none' : 'block';
  hist.forEach(h => {
    const d = document.createElement('div');
    d.className = 'hist-item';
    const dt = new Date(h.ts);
    d.innerHTML = '';
    d.appendChild(document.createTextNode(h.title));
    const sm = document.createElement('small');
    sm.textContent = dt.toLocaleDateString() + ' ' + dt.toLocaleTimeString().slice(0, 5);
    d.appendChild(sm);
    d.onclick = () => {
      openSide(false);
      session = h.messages.slice();
      curId = h.id;
      loadSession(h.messages);
    };
    pane.appendChild(d);
  });
}
function renderGallery() {
  const g = document.getElementById('gallery');
  const empty = document.getElementById('imgEmpty');
  g.innerHTML = '';
  empty.style.display = gal.length ? 'none' : 'block';
  gal.forEach(it => {
    const a = document.createElement('a');
    a.href = it.url; a.target = '_blank'; a.rel = 'noopener';
    const im = document.createElement('img');
    im.src = it.url; im.alt = it.prompt || ''; im.loading = 'lazy';
    a.appendChild(im); g.appendChild(a);
  });
}
function persistSession() {
  if (!session.length) return;
  const title = ((session.find(m => m.role === 'user') || {}).text || 'Chat').slice(0, 70);
  const item = { id: curId, title: title, ts: Date.now(), messages: session.slice(-40) };
  const i = hist.findIndex(h => h.id === curId);
  if (i >= 0) hist[i] = item; else hist.unshift(item);
  hist = hist.slice(0, 25);
  saveLS(LS_HIST, hist);
  renderHistory();
}
function loadSession(msgs) {
  loadingSession = true;
  chat.innerHTML = '';
  msgs.forEach(m => addMsg(m.role === 'user' ? 'user' : 'ai', m.text));
  loadingSession = false;
}
document.getElementById('newChat').addEventListener('click', () => {
  openSide(false);
  session = [];
  curId = String(Date.now());
  setAttached(null);
  chat.innerHTML = '';
  const h = document.createElement('div');
  h.className = 'hero';
  h.id = 'hero';
  h.innerHTML = '<h2>नमस्ते, मैं Harry AI हूँ ✨</h2><p>कुछ भी पूछिए, किसी का नाम search कीजिए, image बनवाइए या अपनी image भेजिए।</p>';
  chat.appendChild(h);
});
renderHistory();
renderGallery();

/* provider availability + limits (real data from /limits) */
fetch('/limits').then(r => r.json()).then(d => {
  const box = document.getElementById('infoBox');
  if (!box) return;
  box.textContent = '';
  const head = document.createElement('div');
  head.style.cssText = 'font-size:12px;color:#9bb1c9;margin-bottom:10px;text-align:left;line-height:1.5';
  head.textContent = 'Plan: FREE · कोई API key frontend में नहीं है — सब server पर';
  box.appendChild(head);
  (d.providers || []).forEach(p => {
    const row = document.createElement('div');
    row.style.cssText = 'text-align:left;font-size:12px;margin:8px 0;line-height:1.45;color:#c9d8ea';
    const b = document.createElement('b');
    b.textContent = (p.free ? '✅ ' : '⛔ ') + p.name;
    const n = document.createElement('div');
    n.style.cssText = 'color:#7f95ad;font-size:11px;margin-top:1px';
    n.textContent = p.note;
    row.appendChild(b);
    row.appendChild(n);
    box.appendChild(row);
  });
}).catch(() => {});

/* ---------- tool chips ---------- */
const TOOLS = {
  code: { mode: 'chat', pre: 'मुझे यह code चाहिए (हिंदी में समझाओ): ' },
  story: { mode: 'chat', pre: 'एक छोटी मज़ेदार कहानी लिखो: ' },
  logo: { mode: 'image', pre: 'minimal modern logo design, ' },
  translate: { mode: 'chat', pre: 'इसका translation करो (हिंदी में): ' },
  summary: { mode: 'chat', pre: 'इस text का summary दे दो:\n' },
  motivation: { mode: 'chat', pre: 'मुझे ज़िंदगी के लिए motivation दो हिंदी में' },
  email: { mode: 'chat', pre: 'यह email professionally लिखो:\n' },
  recipe: { mode: 'chat', pre: 'इसकी recipe बताओ हिंदी में: ' }
};
document.querySelectorAll('.tool-chip').forEach(c => c.addEventListener('click', () => {
  if (c.classList.contains('off')) {
    alert('यह feature अभी उपलब्ध नहीं है — इसके लिए paid API key / GPU चाहिए। मौजूदा free setup में सिर्फ chat, search, image generation, voice और upload चलते हैं।');
    return;
  }
  const t = TOOLS[c.dataset.tool];
  if (!t) return;
  document.querySelectorAll('.mode[data-mode]').forEach(x => x.classList.toggle('active', x.dataset.mode === t.mode));
  mode = t.mode;
  input.value = t.pre;
  input.placeholder = MODE_PLACEHOLDER[mode] || MODE_PLACEHOLDER.chat;
  input.focus();
}));

function scrollDown() { window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' }); }

/* ---------- Voice ---------- */
const HINDI_VOICE_NAMES = /lekha|swara|neerja|kalpana|google हिन्दी|google hindi|hemant|hindi/i;
function scoreVoice(v) {
  const s = (v.name + ' ' + v.lang).toLowerCase();
  if (/hi[-_]?in|hindi/.test(s)) return 100;
  if (/en[-_]?in/.test(s)) return 60;
  return 0;
}
function loadVoices() {
  const voices = window.speechSynthesis ? window.speechSynthesis.getVoices() : [];
  let best = null, bestScore = 0, fallback = null;
  for (const v of voices) {
    if (!fallback) fallback = v;
    const sc = scoreVoice(v);
    if (sc > bestScore) { bestScore = sc; best = v; }
  }
  hindiVoice = bestScore >= 60 ? best : null;
  anyVoice = best || fallback;
}
if (window.speechSynthesis) {
  loadVoices();
  window.speechSynthesis.onvoiceschanged = loadVoices;
}

const voiceSel = document.getElementById('voiceSel');
voiceSel.value = localStorage.getItem('harry_voice') || 'hi-IN-SwaraNeural';
if (!voiceSel.value) voiceSel.value = 'hi-IN-SwaraNeural';
voiceSel.addEventListener('change', () => localStorage.setItem('harry_voice', voiceSel.value));

let ttsRate = 0;
const SPEEDS = [0.85, 1, 1.15];
const speedToggle = document.getElementById('speedToggle');
function applySpeed() {
  const s = SPEEDS[Number(localStorage.getItem('harry_speed') || 1)];
  ttsRate = Math.round((s - 1) * 100);
  speedToggle.textContent = (s === 1 ? '⚡' : s < 1 ? '🐢' : '🐇') + ' ' + s + 'x';
}
applySpeed();
speedToggle.addEventListener('click', () => {
  let i = Number(localStorage.getItem('harry_speed') || 1);
  i = (i + 1) % SPEEDS.length;
  localStorage.setItem('harry_speed', i);
  applySpeed();
});

let currentAudio = null;
function stopAudio() {
  if (currentAudio) { try { currentAudio.pause(); } catch (e) {} currentAudio = null; }
  if (window.speechSynthesis) window.speechSynthesis.cancel();
}

function setVoice(on) {
  voiceOn = on;
  voiceToggle.classList.toggle('on', on);
  voiceToggle.textContent = on ? '🔊 आवाज़: ON' : '🔇 आवाज़: OFF';
  if (!on) stopAudio();
}
voiceToggle.addEventListener('click', () => setVoice(!voiceOn));

function speakBrowser(text) {
  if (!window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const sentences = text.match(/[^.!?।\n]+[.!?।\n]?/g) || [text];
  const chunks = [];
  let cur = '';
  for (const s of sentences) {
    if ((cur + s).length > 210 && cur) { chunks.push(cur); cur = s; }
    else cur += s;
  }
  if (cur) chunks.push(cur);
  for (const c of chunks.slice(0, 8)) {
    const u = new SpeechSynthesisUtterance(c);
    if (hindiVoice) { u.voice = hindiVoice; u.lang = hindiVoice.lang; }
    else if (anyVoice) { u.voice = anyVoice; u.lang = anyVoice.lang; }
    else u.lang = 'hi-IN';
    u.rate = 0.97; u.pitch = 1.02;
    window.speechSynthesis.speak(u);
  }
}

async function speak(text) {
  if (!voiceOn || !text) return;
  stopAudio();
  const clean = String(text).replace(/[*#`_>|]/g, '').replace(/\s+/g, ' ').trim();
  if (!clean) return;
  const short = clean.slice(0, 1400);
  try {
    const url = '/tts?text=' + encodeURIComponent(short)
      + '&voice=' + encodeURIComponent(voiceSel.value) + '&rate=' + ttsRate;
    const a = new Audio(url);
    currentAudio = a;
    a.onended = () => { if (currentAudio === a) currentAudio = null; };
    await a.play();
    return;
  } catch (e) {
    /* server TTS unavailable - fall back to browser voice */
  }
  speakBrowser(short);
}

/* unlock audio on first tap (needed on iPhone) */
document.addEventListener('pointerdown', function unlock() {
  try {
    const s = new Audio('data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAAA=');
    s.play().catch(() => {});
  } catch (e) {}
}, { once: true });

/* ---------- Chat messages ---------- */
function addMsg(role, text, opts) {
  opts = opts || {};
  const h = document.getElementById('hero');
  if (h) h.remove();
  const row = document.createElement('div');
  row.className = 'msg-row ' + (role === 'user' ? 'user' : 'ai');
  const avatar = document.createElement('div');
  avatar.className = 'avatar ' + (role === 'user' ? 'me' : 'ai');
  avatar.textContent = role === 'user' ? '🙂' : '🤖';
  const bubble = document.createElement('div');
  bubble.className = 'msg';
  if (text) {
    const parts = String(text).split('\n');
    bubble.appendChild(document.createTextNode(parts.join('\n')));
  }
  if (role === 'user') { row.appendChild(bubble); row.appendChild(avatar); }
  else {
    row.appendChild(avatar); row.appendChild(bubble);
    if (!opts.noTools) {
      const tools = document.createElement('div');
      tools.className = 'tools';
      const copy = document.createElement('button');
      copy.className = 'tool-btn'; copy.type = 'button'; copy.textContent = 'Copy';
      copy.onclick = () => navigator.clipboard.writeText(opts.plain || text).then(() => {
        copy.textContent = 'Copied!'; setTimeout(() => copy.textContent = 'Copy', 1200);
      });
      const again = document.createElement('button');
      again.className = 'tool-btn'; again.type = 'button'; again.textContent = '🔊 सुनो';
      again.onclick = () => speak(opts.plain || text);
      tools.appendChild(copy); tools.appendChild(again);
      bubble.appendChild(tools);
    }
  }
  chat.appendChild(row);
  scrollDown();
  if (!loadingSession && (role === 'user' || role === 'ai') && text) {
    session.push({ role: role === 'user' ? 'user' : 'ai', text: String(text) });
    persistSession();
  }
  return bubble;
}

function addTyping() {
  const row = document.createElement('div');
  row.className = 'msg-row ai';
  row.id = 'typingRow';
  row.innerHTML = '<div class="avatar ai">🤖</div><div class="msg typing"><div class="dots"><span></span><span></span><span></span></div> Harry AI सोच रहा है...</div>';
  chat.appendChild(row);
  scrollDown();
}
function removeTyping() { const t = document.getElementById('typingRow'); if (t) t.remove(); }

/* ---------- Chat API ---------- */
async function sendChat(prompt) {
  addMsg('user', prompt);
  history.push({ role: 'user', content: prompt });
  addTyping();
  btn.disabled = true;
  try {
    const res = await fetch('/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages: history.slice(-12), model: modelSel.value, image: attachedImage || undefined })
    });
    const data = await res.json();
    removeTyping();
    const text = data.response || data.detail || JSON.stringify(data);
    addMsg('ai', text);
    if (data.response) history.push({ role: 'assistant', content: data.response });
    speak(text);
  } catch (err) {
    removeTyping();
    addMsg('ai', 'Error: ' + err + '\n(Server सोया हो तो 30-50 सेकंड बाद फिर try करें)');
  } finally {
    btn.disabled = false;
    input.focus();
  }
}

/* ---------- Search ---------- */
function renderSearch(data) {
  if (hero && hero.parentNode) hero.remove();
  const row = document.createElement('div');
  row.className = 'msg-row ai';
  const avatar = document.createElement('div');
  avatar.className = 'avatar ai';
  avatar.textContent = '🔍';
  const card = document.createElement('div');
  card.className = 'card';
  const h = document.createElement('h3');
  h.textContent = data.title || ('Search: ' + data.query);
  card.appendChild(h);
  if (data.image) {
    const im = document.createElement('img');
    im.className = 'thumb'; im.src = data.image; im.alt = data.title || '';
    im.onerror = () => im.remove();
    card.appendChild(im);
  }
  if (data.summary) {
    const p = document.createElement('p');
    p.textContent = data.summary;
    card.appendChild(p);
  }
  if (data.images && data.images.length) {
    const strip = document.createElement('div');
    strip.className = 'img-strip';
    data.images.forEach(url => {
      const a = document.createElement('a');
      a.href = url; a.target = '_blank'; a.rel = 'noopener';
      const im = document.createElement('img');
      im.src = url; im.loading = 'lazy'; im.alt = '';
      im.onerror = () => a.remove();
      a.appendChild(im); strip.appendChild(a);
    });
    card.appendChild(strip);
  }
  if (data.related && data.related.length) {
    const ul = document.createElement('ul');
    ul.className = 'related';
    data.related.slice(0, 6).forEach(r => {
      const li = document.createElement('li');
      const a = document.createElement('a');
      a.href = r.url; a.target = '_blank'; a.rel = 'noopener';
      a.textContent = r.title;
      li.appendChild(a);
      ul.appendChild(li);
    });
    card.appendChild(ul);
  }
  const src = document.createElement('div');
  src.className = 'src';
  src.innerHTML = 'स्रोत: ' + (data.url
    ? '<a href="' + data.url + '" target="_blank" rel="noopener">' + (data.source || data.url) + '</a>'
    : (data.source || 'Wikipedia / DuckDuckGo'));
  card.appendChild(src);
  const tools = document.createElement('div');
  tools.className = 'tools';
  const more = document.createElement('button');
  more.className = 'tool-btn'; more.type = 'button'; more.textContent = '💬 इस पर AI से और पूछें';
  more.onclick = () => sendChat('इस बारे में और जानकारी दो: ' + (data.title || data.query) + (data.summary ? ' — ' + data.summary.slice(0, 300) : ''));
  const hear = document.createElement('button');
  hear.className = 'tool-btn'; hear.type = 'button'; hear.textContent = '🔊 सुनो';
  hear.onclick = () => speak((data.title ? data.title + '. ' : '') + (data.summary || ''));
  tools.appendChild(more); tools.appendChild(hear);
  card.appendChild(tools);
  row.appendChild(avatar); row.appendChild(card);
  chat.appendChild(row);
  scrollDown();
  if (!loadingSession && data.summary) {
    session.push({ role: 'ai', text: '🔍 ' + (data.title || data.query) + ': ' + data.summary.slice(0, 400) });
    persistSession();
  }
  speak((data.title ? data.title + '. ' : '') + (data.summary || ''));
}

async function sendSearch(q, fallbackChat) {
  addMsg('user', '🔍 ' + q);
  addTyping();
  btn.disabled = true;
  try {
    const res = await fetch('/search?q=' + encodeURIComponent(q));
    const data = await res.json();
    removeTyping();
    if (data.detail) {
      if (fallbackChat) sendChat(q);
      else addMsg('ai', data.detail);
    }
    else renderSearch(data);
  } catch (err) {
    removeTyping();
    addMsg('ai', 'Search error: ' + err);
  } finally {
    btn.disabled = false;
    input.focus();
  }
}

/* ---------- Image generation ---------- */
async function sendImage(prompt) {
  addMsg('user', '🎨 ' + prompt);
  const bubble = addMsg('ai', '🎨 Image बन रही है... थोड़ा इंतज़ार करें', { noTools: true });
  btn.disabled = true;
  const src = '/image?prompt=' + encodeURIComponent(prompt) + '&w=768&h=768';
  const img = document.createElement('img');
  img.className = 'chat-img';
  img.alt = prompt;
  img.onload = () => {
    bubble.textContent = '';
    bubble.appendChild(img);
    gal.unshift({ url: src, prompt: prompt, ts: Date.now() });
    gal = gal.slice(0, 30);
    saveLS(LS_GAL, gal);
    renderGallery();
    const tools = document.createElement('div');
    tools.className = 'tools';
    const dl = document.createElement('a');
    dl.className = 'tool-btn'; dl.href = src; dl.download = 'harry-ai-image.jpg';
    dl.textContent = '⬇️ Download';
    const newtab = document.createElement('a');
    newtab.className = 'tool-btn'; newtab.href = src; newtab.target = '_blank';
    newtab.textContent = '↗️ खोलें';
    tools.appendChild(dl); tools.appendChild(newtab);
    bubble.appendChild(tools);
    btn.disabled = false;
    scrollDown();
  };
  img.onerror = async () => {
    bubble.textContent = 'Image नहीं बन पाई 😕 — web पर search करके दिखाता हूँ...';
    btn.disabled = false;
    try {
      const res = await fetch('/search?q=' + encodeURIComponent(prompt));
      const data = await res.json();
      if (data.detail) bubble.textContent = 'Image नहीं बन पाई और search में भी कुछ नहीं मिला। दूसरे शब्दों में try करें।';
      else renderSearch(data);
    } catch (e) {
      bubble.textContent = 'Image नहीं बन पाई — दोबारा try करें।';
    }
  };
  img.src = src;
}

/* ---------- Upload ---------- */
let attachedImage = null;
function setAttached(url, name) {
  attachedImage = url;
  const chip = document.getElementById('attachChip');
  const nm = document.getElementById('attachName');
  if (url) { chip.style.display = 'inline-flex'; nm.textContent = name || url.split('/').pop(); }
  else { chip.style.display = 'none'; nm.textContent = ''; }
}
document.getElementById('attachClear').addEventListener('click', () => setAttached(null));
attachBtn.addEventListener('click', () => fileInput.click());
async function uploadFile(f) {
  if (!f || !f.type.startsWith('image/')) return;
  addMsg('user', '📎 ' + f.name);
  try {
    const res = await fetch('/upload', { method: 'POST', headers: { 'Content-Type': f.type || 'application/octet-stream' }, body: f });
    const data = await res.json();
    if (data.url) {
      setAttached(data.url, f.name);
      const bubble = addMsg('ai', '');
      const im = document.createElement('img');
      im.className = 'chat-img'; im.src = data.url; im.alt = f.name;
      bubble.appendChild(im);
      const note = document.createElement('div');
      note.style.cssText = 'margin-top:8px;font-size:12.5px;color:#9bb1c9';
      note.textContent = 'Image अपलोड हो गई ✅ 30 मिनट बाद अपने आप delete हो जाएगी (server पर हमेशा save नहीं रहती)। नीचे से edit या delete करें।';
      bubble.appendChild(note);
      const bar = document.createElement('div');
      bar.className = 'tools';
      [['gray', '🎨 Grey'], ['blur', '🌫️ Blur'], ['sharpen', '✨ Sharp'], ['rotate', '🔄 Rotate'], ['flip', '🔃 Flip'], ['small', '📉 Small'], ['png', '🖼️ PNG']]
        .forEach(([op, label]) => {
          const b = document.createElement('button');
          b.className = 'tool-btn'; b.type = 'button'; b.textContent = label;
          b.onclick = () => editImage(data.url, op);
          bar.appendChild(b);
        });
      const del = document.createElement('button');
      del.className = 'tool-btn'; del.type = 'button'; del.textContent = '🗑️ Delete';
      del.onclick = async () => {
        try { await fetch(data.url, { method: 'DELETE' }); } catch (e) {}
        const row = bubble.closest('.msg-row');
        if (row) row.remove();
        if (attachedImage === data.url) setAttached(null);
      };
      bar.appendChild(del);
      bubble.appendChild(bar);
      sendChat('इस image में क्या है? हिंदी में संक्षेप में बताओ।');
    } else addMsg('ai', data.detail || 'Upload failed');
  } catch (err) { addMsg('ai', 'Upload error: ' + err); }
}
fileInput.addEventListener('change', () => {
  const f = fileInput.files && fileInput.files[0];
  fileInput.value = '';
  uploadFile(f);
});
/* drag & drop + paste image */document.addEventListener('dragover', (e) => e.preventDefault());
document.addEventListener('drop', (e) => {
  e.preventDefault();
  const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
  if (f) uploadFile(f);
});
document.addEventListener('paste', (e) => {
  const items = e.clipboardData && e.clipboardData.items;
  if (!items) return;
  for (const it of items) {
    if (it.type.startsWith('image/')) { uploadFile(it.getAsFile()); break; }
  }
});

async function editImage(url, op) {
  const file = url.split('/').pop();
  addMsg('user', '✏️ Edit: ' + op);
  addTyping();
  try {
    const r = await fetch('/edit-image?file=' + encodeURIComponent(file) + '&op=' + encodeURIComponent(op));
    const d = await r.json();
    removeTyping();
    if (d.url) {
      const b = addMsg('ai', '');
      const im = document.createElement('img');
      im.className = 'chat-img'; im.src = d.url;
      b.appendChild(im);
      const tools = document.createElement('div');
      tools.className = 'tools';
      const a = document.createElement('a');
      a.className = 'tool-btn'; a.href = d.url; a.download = 'edited.' + (op === 'png' ? 'png' : 'jpg');
      a.textContent = '⬇️ Download';
      const del = document.createElement('button');
      del.className = 'tool-btn'; del.type = 'button'; del.textContent = '🗑️ Delete';
      del.onclick = async () => {
        try { await fetch(d.url, { method: 'DELETE' }); } catch (e) {}
        const row = b.closest('.msg-row');
        if (row) row.remove();
      };
      tools.appendChild(a);
      tools.appendChild(del);
      b.appendChild(tools);
    } else addMsg('ai', d.detail || 'Edit failed');
  } catch (e) {
    removeTyping();
    addMsg('ai', 'Edit error: ' + e);
  }
}

/* ---------- Submit ---------- */
function looksLikeImage(v) {
  return /(image|img\b|photo|picture|draw|poster|wallpaper|logo|portrait|face|तस्वीर|फोटो|चित्र|इमेज|पोस्टर|छवि|चेहरा|ફોટો|ચિત્ર|છબી)/i.test(v)
    && !/(code|python|script|html|css)/i.test(v);
}
function wantsExistingPhoto(v) {
  return /(photo|image|img\b|picture|तस्वीर|फोटो|चित्र|छवि|चेहरा|ફોટો|ચિત્ર|છબી)/i.test(v)
    && !/(banao|बनाओ|बना दो|bana do|make|create|generate|draw|design|cartoon|anime|wallpaper|poster)/i.test(v);
}
function extractTopic(v) {
  let t = ' ' + v + ' ';
  t = t.replace(/(तस्वीर|फोटो|चित्र|छवि|चेहरा|दिखाओ|दिखाइए|चाहिए|दीजिए|भेजो|भेजिए|कीजिए|ફોટો|ચિત્ર|છબી|બતાવો|આપો|જોઈએ)/g, ' ');
  t = t.replace(/\b(photo|image|img|picture|pic|show|please|pls|send|dedo|dikhao|chahiye|do|de)\b/gi, ' ');
  t = t.replace(/\s+\b(ka|ki|ke|k)\b\s*$/i, ' ');
  t = t.replace(/\s+\b(का|की|के)\b\s*$/i, ' ');
  return t.replace(/[?।!.,]+/g, ' ').replace(/\s+/g, ' ').trim();
}
document.getElementById('imgBtn').addEventListener('click', () => {
  const v = input.value.trim();
  if (!v) {
    input.placeholder = 'पहले image का description लिखें (जैसे: समुद्र पर सूर्यास्त), फिर 🎨 दबाएँ';
    input.focus();
    return;
  }
  input.value = '';
  sendImage(v);
});

form.addEventListener('submit', (e) => {
  e.preventDefault();
  const v = input.value.trim();
  if (!v || btn.disabled) return;
  input.value = '';
  if (chips && chips.parentNode) chips.style.display = 'none';
  if (mode === 'search') sendSearch(v);
  else if (mode === 'image') sendImage(v);
  else if (wantsExistingPhoto(v)) {
    const topic = extractTopic(v);
    sendSearch(topic || v, true);
  }
  else if (looksLikeImage(v)) sendImage(v);
  else sendChat(v);
});

document.querySelectorAll('.chip').forEach(c => c.addEventListener('click', () => sendChat(c.dataset.q)));

/* ---------- Mic input ---------- */
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
if (SR) {
  recognition = new SR();
  recognition.lang = lang;
  recognition.interimResults = true;
  recognition.onresult = (e) => {
    let t = '';
    for (let i = 0; i < e.results.length; i++) t += e.results[i][0].transcript;
    input.value = t;
  };
  recognition.onend = () => { micBtn.classList.remove('listening'); micBtn.textContent = '🎤'; };
  recognition.onerror = () => { micBtn.classList.remove('listening'); micBtn.textContent = '🎤'; };
}
micBtn.addEventListener('click', () => {
  if (!recognition) { alert('इस browser में voice input support नहीं है। Chrome use करें।'); return; }
  if (micBtn.classList.contains('listening')) { recognition.stop(); return; }
  try { recognition.start(); micBtn.classList.add('listening'); micBtn.textContent = '🔴'; } catch (e) {}
});
</script>
</body>
</html>
"""


def provider_name() -> str:
    host = urllib.parse.urlparse(AI_BASE_URL).hostname or AI_BASE_URL
    if host in ("127.0.0.1", "localhost"):
        return "local"
    return host


def http_json(url: str, timeout: int = 20) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "HarryAI/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


CHAT_MODELS = ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b", "allam-2-7b"]


def call_ai(messages: list, model: str = "") -> str:
    import datetime

    today = datetime.date.today().isoformat()
    if messages and messages[0].get("role") == "system":
        note = (
            f" Today is {today}. If asked about very recent news, match scores or prices "
            "you may not know, say you may not have the latest info and suggest using the "
            "🔍 Web Search mode in the app."
        )
        messages = [dict(messages[0], content=messages[0]["content"] + note)] + messages[1:]
    payload = {
        "model": model or AI_MODEL,
        "messages": messages,
        "temperature": 0.5,
        "max_tokens": 1024,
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
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode())
        return data["choices"][0]["message"]["content"].strip()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        raise HTTPException(status_code=502, detail=f"AI API error {exc.code}: {detail}") from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"AI API unavailable: {exc}") from exc


def image_data_uri(path: Path) -> str:
    import base64
    import io

    raw = path.read_bytes()
    if PIL_OK:
        try:
            im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
            im.thumbnail((1024, 1024))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=85)
            raw = buf.getvalue()
            return "data:image/jpeg;base64," + base64.b64encode(raw).decode()
        except Exception:
            pass
    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(raw).decode()


def call_vision(prompt: str, image_path: Path) -> str:
    payload = {
        "model": VISION_MODEL,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": image_data_uri(image_path)}},
            ],
        }],
        "max_tokens": 1024,
    }
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "HarryAI/1.0",
        "Authorization": f"Bearer {VISION_API_KEY}",
    }
    req = urllib.request.Request(
        f"{VISION_BASE_URL}/chat/completions",
        data=json.dumps(payload).encode(),
        headers=headers,
    )
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode())
            return data["choices"][0]["message"]["content"].strip()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:300]
            last = f"Vision API error {exc.code}: {detail}"
            if exc.code not in (429, 500, 502, 503, 504):
                break
        except Exception as exc:
            last = f"Vision API unavailable: {exc}"
        time.sleep(2 + attempt * 2)
    raise HTTPException(status_code=502, detail=last or "Vision failed")


@app.get("/", response_class=HTMLResponse)
def home():
    return PAGE.replace("__MODEL__", f"{AI_MODEL} &middot; {provider_name()}")


@app.get("/status")
def status():
    return {"status": "online", "server": SERVER_NAME, "model": AI_MODEL, "provider": provider_name()}


@app.get("/health")
def health():
    return {"ok": True, "model": AI_MODEL, "provider": provider_name()}


@app.get("/chat")
def chat_get(prompt: str = Query(..., min_length=1, max_length=2000)):
    text = call_ai([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ])
    return {"response": text, "model": AI_MODEL, "provider": provider_name()}


@app.post("/chat")
async def chat_post(request: Request):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")
    msgs = body.get("messages")
    if not isinstance(msgs, list) or not msgs:
        raise HTTPException(status_code=400, detail="messages list required")
    clean = []
    for m in msgs[-12:]:
        role = m.get("role")
        content = str(m.get("content", ""))[:4000]
        if role in ("user", "assistant") and content:
            clean.append({"role": role, "content": content})
    if not clean:
        raise HTTPException(status_code=400, detail="no valid messages")
    model = body.get("model") or ""
    if model not in CHAT_MODELS:
        model = ""
    image = body.get("image") or ""
    img_path = None
    if image:
        p = UPLOAD_DIR / Path(str(image)).name
        if p.exists():
            img_path = p
    if img_path:
        if not VISION_API_KEY:
            raise HTTPException(
                status_code=501,
                detail="Image देखने के लिए VISION_API_KEY (Gemini key) server पर सेट करें।",
            )
        last_user = [m["content"] for m in clean if m["role"] == "user"][-1]
        text = call_vision(
            SYSTEM_PROMPT + "\n\nयूज़र ने एक image भेजी है और पूछा: " + last_user,
            img_path,
        )
        return {"response": text, "model": VISION_MODEL, "provider": "vision"}
    text = call_ai([{"role": "system", "content": SYSTEM_PROMPT}] + clean, model)
    return {"response": text, "model": model or AI_MODEL, "provider": provider_name()}


@app.get("/models")
def models():
    return {"default": AI_MODEL, "models": CHAT_MODELS, "provider": provider_name()}


@app.get("/image")
def image(prompt: str = Query(..., min_length=1, max_length=500), w: int = 768, h: int = 768):
    w = max(256, min(1024, w))
    h = max(256, min(1024, h))
    url = (
        "https://image.pollinations.ai/prompt/"
        + urllib.parse.quote(prompt)
        + f"?width={w}&height={h}&nologo=true"
    )
    last_err = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "HarryAI/1.0"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
                ctype = resp.headers.get("Content-Type", "image/jpeg")
            if data and not ctype.startswith("application/json"):
                return Response(content=data, media_type=ctype, headers={"Cache-Control": "public, max-age=86400"})
            last_err = "empty or json response"
        except urllib.error.HTTPError as exc:
            last_err = f"HTTP {exc.code}"
            if exc.code not in (402, 429, 500, 502, 503, 504):
                break
        except Exception as exc:
            last_err = str(exc)
        time.sleep(2 + attempt * 2)
    raise HTTPException(status_code=502, detail=f"Image generation failed: {last_err} (थोड़ी देर बाद फिर try करें)")


@app.get("/search")
def search(q: str = Query(..., min_length=1, max_length=300)):
    q = q.strip()
    out = {"query": q, "title": q, "summary": "", "image": "", "url": "", "source": "", "images": [], "related": []}

    # 1) DuckDuckGo instant answer (good for people / companies / places)
    try:
        ddg = http_json("https://api.duckduckgo.com/?" + urllib.parse.urlencode(
            {"q": q, "format": "json", "no_html": 1, "skip_disambig": 1}))
        if ddg.get("Heading"):
            out["title"] = ddg["Heading"]
        if ddg.get("AbstractText"):
            out["summary"] = ddg["AbstractText"]
            out["url"] = ddg.get("AbstractURL") or ""
            out["source"] = ddg.get("AbstractSource") or "DuckDuckGo"
        if ddg.get("Image"):
            out["image"] = ddg["Image"] if ddg["Image"].startswith("http") else "https://duckduckgo.com" + ddg["Image"]
        for topic in (ddg.get("RelatedTopics") or [])[:8]:
            if isinstance(topic, dict) and topic.get("FirstURL"):
                out["related"].append({"title": topic.get("Text", "")[:90], "url": topic["FirstURL"]})
            elif isinstance(topic, dict) and topic.get("Topics"):
                for sub in topic["Topics"][:3]:
                    if sub.get("FirstURL"):
                        out["related"].append({"title": sub.get("Text", "")[:90], "url": sub["FirstURL"]})
    except Exception:
        pass

    # 2) Wikipedia (Hindi first, then English) - summary + page image
    for lang in ("hi", "en"):
        if out["summary"] and out["image"]:
            break
        try:
            api = f"https://{lang}.wikipedia.org/w/api.php"
            s = http_json(api + "?" + urllib.parse.urlencode(
                {"action": "query", "list": "search", "srsearch": q, "format": "json", "srlimit": 3}))
            hits = (s.get("query", {}).get("search") or [])
            if not hits:
                continue
            title = hits[0]["title"]
            summ = http_json(
                f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(title)}")
            if not out["summary"] and summ.get("extract"):
                out["summary"] = summ["extract"]
                out["title"] = summ.get("title") or title
                out["url"] = (summ.get("content_urls", {}).get("desktop", {}) or {}).get("page", "")
                out["source"] = f"Wikipedia ({lang})"
            if not out["image"] and summ.get("thumbnail", {}).get("source"):
                out["image"] = summ["thumbnail"]["source"]
            for h in hits[1:]:
                out["related"].append({
                    "title": h["title"],
                    "url": f"https://{lang}.wikipedia.org/wiki/{urllib.parse.quote(h['title'].replace(' ', '_'))}",
                })
        except Exception:
            continue

    # 3) Web image search (Openverse - free, no key)
    try:
        ov = http_json("https://api.openverse.org/v1/images/?" + urllib.parse.urlencode({"q": q, "page_size": 6}))
        for r in ov.get("results", []):
            u = r.get("thumbnail") or r.get("url")
            if u and u.startswith("http") and u not in out["images"]:
                out["images"].append(u)
    except Exception:
        pass

    if not out["summary"] and not out["related"] and not out["images"]:
        raise HTTPException(status_code=404, detail=f"'{q}' के लिए कुछ नहीं मिला — दूसरे शब्दों में try करें।")
    return out


@app.post("/upload")
async def upload(request: Request):
    data = await request.body()
    if not data:
        raise HTTPException(status_code=400, detail="empty file")
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="file too big (max 15MB)")
    cleanup_dir(UPLOAD_DIR, UPLOAD_MAX_AGE, UPLOAD_MAX_FILES)
    ctype = request.headers.get("content-type", "application/octet-stream").split(";")[0].strip()
    ext = mimetypes.guess_extension(ctype) or ".bin"
    file_id = uuid.uuid4().hex
    path = UPLOAD_DIR / f"{file_id}{ext}"
    path.write_bytes(data)
    return {"id": file_id, "url": f"/upload/{file_id}{ext}", "type": ctype, "size": len(data)}


@app.get("/upload/{file_name}")
def get_upload(file_name: str):
    safe = Path(file_name).name
    path = UPLOAD_DIR / safe
    if not path.exists():
        raise HTTPException(status_code=404, detail="not found")
    ctype = mimetypes.guess_type(safe)[0] or "application/octet-stream"
    return FileResponse(path, media_type=ctype)


@app.delete("/upload/{file_name}")
def delete_upload(file_name: str):
    p = UPLOAD_DIR / Path(file_name).name
    if p.exists():
        try:
            p.unlink()
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"delete failed: {exc}") from exc
    return {"deleted": True}


@app.get("/edit-image")
def edit_image(file: str = Query(..., min_length=1), op: str = Query(...)):
    if not PIL_OK:
        raise HTTPException(status_code=501, detail="Pillow not installed")
    if op not in EDIT_OPS:
        raise HTTPException(status_code=400, detail=f"op must be one of {EDIT_OPS}")
    src = UPLOAD_DIR / Path(file).name
    if not src.exists():
        raise HTTPException(status_code=404, detail="file not found")
    try:
        im = ImageOps.exif_transpose(Image.open(src))
        if op == "gray":
            im = ImageOps.grayscale(im)
        elif op == "blur":
            im = im.filter(ImageFilter.GaussianBlur(3))
        elif op == "sharpen":
            im = im.filter(ImageFilter.SHARPEN)
        elif op == "rotate":
            im = im.rotate(-90, expand=True)
        elif op == "flip":
            im = ImageOps.mirror(im)
        elif op == "small":
            im.thumbnail((512, 512))
        ext = ".png" if op == "png" else ".jpg"
        out = UPLOAD_DIR / f"{uuid.uuid4().hex}{ext}"
        if ext == ".jpg":
            im.convert("RGB").save(out, "JPEG", quality=88)
        else:
            im.save(out, "PNG")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"edit failed: {exc}") from exc
    return {"url": f"/upload/{out.name}", "op": op}


@app.get("/tts")
def tts(text: str = Query(..., min_length=1, max_length=1500), voice: str = "", rate: int = 0):
    if not EDGE_TTS_OK:
        raise HTTPException(status_code=501, detail="TTS not installed")
    if voice not in TTS_VOICES:
        voice = "hi-IN-SwaraNeural"
    rate = max(-40, min(60, rate))
    cleanup_dir(TTS_DIR, 10 * 60, 50)
    out = TTS_DIR / f"{uuid.uuid4().hex}.mp3"

    async def gen():
        comm = edge_tts.Communicate(text[:1500], voice, rate=f"{rate:+d}%")
        await comm.save(str(out))

    try:
        asyncio.run(gen())
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"TTS failed: {exc}") from exc
    if not out.exists() or out.stat().st_size == 0:
        raise HTTPException(status_code=502, detail="TTS produced no audio")
    return FileResponse(out, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@app.get("/limits")
def limits():
    return {
        "plan": "free",
        "providers": [
            {"name": "Groq (AI chat)", "free": True,
             "note": "API key server पर env var में; free tier rate limits लागू होते हैं"},
            {"name": "Gemini vision (image देखना)", "free": bool(VISION_API_KEY),
             "note": "API key server पर सेट है" if VISION_API_KEY else "VISION_API_KEY सेट नहीं - image समझने के लिए Gemini key चाहिए"},
            {"name": "Edge TTS (आवाज़)", "free": True,
             "note": "Microsoft की public service; best-effort, हमेशा guarantee नहीं"},
            {"name": "Pollinations (image)", "free": True,
             "note": "best-effort; busy होने पर retry होता है, कुछ prompts policy से मना भी हो सकते हैं"},
            {"name": "Wikipedia / DuckDuckGo / Openverse (search)", "free": True,
             "note": "public APIs, कोई key नहीं"},
            {"name": "Render hosting", "free": True,
             "note": "15 min inactivity पर sleep; पहला request 30-60s ले सकता है"},
            {"name": "Video / Music generation", "free": False,
             "note": "अभी उपलब्ध नहीं - paid API या GPU चाहिए"},
            {"name": "Image editing / face preservation", "free": False,
             "note": "अभी उपलब्ध नहीं - paid vision model चाहिए"},
        ],
    }


@app.get("/voices")
def voices():
    return {"voices": [{"id": k, "label": v} for k, v in TTS_VOICES.items()],
            "default": "hi-IN-SwaraNeural", "engine": "edge-tts" if EDGE_TTS_OK else "browser"}


@app.exception_handler(HTTPException)
async def http_exc_handler(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
