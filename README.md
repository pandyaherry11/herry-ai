# Harry AI — Cloud Deploy (Free Host + Free AI API)

Mac बंद होने पर भी चलने वाला 24×7 AI server.
FastAPI app हल्का है (~80 MB RAM) — AI का जवाब बाहर की free API से आता है.

---

## Step 1 — Free AI API key बनाइए (2 min)

**Groq (recommended — fast + free):**
1. https://console.groq.com खोलें → Sign up (Google से भी हो जाता है)
2. API Keys → Create API Key → कॉपी करें (`gsk_...`)

(विकल्प) **Google Gemini:** https://aistudio.google.com → Get API key
(विकल्प) **OpenRouter:** https://openrouter.ai/keys

---

## Step 2 — Code GitHub पर डालिए

1. https://github.com → New repository → नाम `harry-ai` → Create
2. इस folder की files upload करें:
   - `main.py`
   - `requirements.txt`
   - `render.yaml`
   - (`Dockerfile` सिर्फ Hugging Face Spaces के लिए)

---

## Step 3 — Render पर deploy (free)

1. https://render.com → Sign up with GitHub
2. **New → Web Service** → `harry-ai` repo चुनें
3. Settings:
   - Runtime: **Python**
   - Plan: **Free**
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
4. **Environment Variables** जोड़ें:

   | Key | Value |
   |---|---|
   | `AI_BASE_URL` | `https://api.groq.com/openai/v1` |
   | `AI_MODEL` | `llama-3.3-70b-versatile` |
   | `AI_API_KEY` | आपकी Groq key (`gsk_...`) |

5. **Create Web Service** → 1–2 min में deploy
6. URL मिलेगा: `https://harry-ai-xxxx.onrender.com` — **यही आपका stable public server है** 🎉

> Render free plan 15 min inactivity के बाद sleep करता है; पहला request ~30–50s ले सकता है, फिर normal.

### Gemini use करना हो तो env बदलें
| Key | Value |
|---|---|
| `AI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai/` |
| `AI_MODEL` | `gemini-2.5-flash` |
| `AI_API_KEY` | Gemini key |

---

## विकल्प — Hugging Face Spaces (Docker)

1. https://huggingface.co → New Space → SDK: **Docker** (free CPU)
2. Files upload: `Dockerfile`, `main.py`, `requirements.txt`
3. Settings → Variables: `AI_BASE_URL`, `AI_MODEL`, `AI_API_KEY`
4. URL: `https://<username>-<space>.hf.space`
   - Free CPU: 2 vCPU / 16 GB, 48h inactivity पर sleep

---

## Endpoints

| Path | काम |
|---|---|
| `/` | Chat UI (browser) |
| `/chat?prompt=...` | JSON AI response |
| `/status` | server + model info |
| `/health` | health check |
| `/docs` | Swagger API docs |

## Env variables

| Variable | Default | मतलब |
|---|---|---|
| `AI_BASE_URL` | `http://127.0.0.1:11434/v1` | OpenAI-compatible API base |
| `AI_API_KEY` | *(खाली)* | API key (Ollama पर ज़रूरत नहीं) |
| `AI_MODEL` | `qwen2.5:1.5b` | model नाम |
