# Harry AI 🤖

Mac बंद होने पर भी चलने वाला AI assistant — FastAPI backend + cloud AI APIs।
**Live:** https://herry-ai-1.onrender.com

कोई भी काम दिखावे का नहीं है: हर button किसी असली API से जुड़ा है, और जो चीज़
उपलब्ध नहीं है वो app में साफ़ "जल्द" (grey) दिखाई जाती है।

---

## ✅ जो अभी काम करता है (सब free tier)

| Feature | कैसे | Provider |
|---|---|---|
| AI chat (memory के साथ) | `POST /chat` | Groq API (`openai/gpt-oss-120b` default; qwen3.8-27b, gpt-oss-20b, allam-2-7b भी) |
| हिंदी / ગુજરાતી / English | model खुद user की भाषा में जवाब देता है | Groq |
| Neural voice (बोलकर जवाब) | `GET /tts` | Microsoft Edge TTS (public service, free) |
| 6 आवाज़ें + speed control | header dropdown + ⚡ | Edge TTS |
| Mic से बोलकर लिखना | Browser SpeechRecognition | Browser (Chrome best) |
| Web search / किसी का नाम | `GET /search` | DuckDuckGo + Wikipedia + Openverse |
| Image generation | `GET /image` | Pollinations (free, no key) |
| Image upload / view | `POST /upload` | अपना ही server (ephemeral storage) |
| History / Gallery | localStorage | Browser |
| Dark/light theme | CSS | Browser |

## ⛔ जो अभी नहीं हो सकता (paid API / GPU चाहिए)

- Video generation, Music generation
- Image editing, background removal, face preservation, 4K upscale
- Uploaded image को AI का *देखना* (vision model चाहिए)
- AI किसी असली इंसान की नकली तस्वीर नहीं बनाता (image service policy) —
  पर नाम search करने पर असली photo (Wikipedia) मिल जाती है

App में इन्हें grey "जल्द" chips के रूप में दिखाया जाता है और दबाने पर साफ़
message आता है कि paid API/GPU चाहिए।

## उपलब्धता और Limits (app में ℹ️ Info panel में भी दिखता है)

- **Render free plan:** 15 min inactivity → sleep; पहला request 30–60s
- **Groq free tier:** rate limits लागू; बहुत ज़्यादा requests पर 429 आ सकता है
- **Pollinations:** best-effort; busy होने पर retry होता है, कुछ prompts policy से मना भी हो सकते हैं
- **Edge TTS:** public service, guarantee नहीं; fail होने पर browser voice fallback चलती है
- कोई भी API unlimited नहीं है

---

## Endpoints

| Path | काम |
|---|---|
| `/` | Chat UI |
| `POST /chat` | `{"messages":[{"role":"user","content":"..."}], "model":"..."}` → AI जवाब |
| `GET /chat?prompt=...` | सीधा AI जवाब (simple) |
| `GET /search?q=...` | summary + photo + related links + web images |
| `GET /image?prompt=...&w=768&h=768` | AI image (JPEG) |
| `GET /tts?text=...&voice=hi-IN-SwaraNeural&rate=0` | आवाज़ (MP3) |
| `GET /voices` | उपलब्ध आवाज़ें |
| `GET /limits` | provider availability + limits |
| `GET /models` | chat models |
| `POST /upload` | raw image bytes (max 15MB) → `{"url":...}` |
| `GET /upload/{file}` | अपलोड की गई image |
| `/status`, `/health` | health check |
| `/docs` | Swagger API docs |

## Environment variables

| Variable | Default | मतलब |
|---|---|---|
| `AI_BASE_URL` | `http://127.0.0.1:11434/v1` | कोई भी OpenAI-compatible API |
| `AI_API_KEY` | *(खाली)* | API key — **सिर्फ server पर**, frontend में कभी नहीं |
| `AI_MODEL` | `openai/gpt-oss-120b` | model नाम |
| `VISION_API_KEY` | *(खाली)* | Gemini key — uploaded image देखने के लिए |
| `VISION_MODEL` | `gemini-3.5-flash-lite` | vision model |
| `VISION_BASE_URL` | Gemini OpenAI-compat URL | vision provider |

---

## 💻 Local installation

```bash
git clone https://github.com/pandyaherry11/herry-ai.git
cd herry-ai
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

export AI_BASE_URL="https://api.groq.com/openai/v1"
export AI_API_KEY="gsk_..."     # अपनी Groq key (कभी commit न करें)
export AI_MODEL="openai/gpt-oss-120b"

uvicorn main:app --host 0.0.0.0 --port 8000
```

खोलें: http://127.0.0.1:8000

**Local Ollama के साथ (बिना key):**
```bash
export AI_BASE_URL="http://127.0.0.1:11434/v1"
export AI_MODEL="qwen2.5:1.5b"
```

## 🐳 Docker

```bash
docker build -t harry-ai .
docker run -p 7860:7860 -e AI_BASE_URL=https://api.groq.com/openai/v1 -e AI_API_KEY=gsk_... harry-ai
```

## ☁️ Render पर deploy (free)

1. Repo Render पर connect करें (Blueprint `render.yaml` से या New → Web Service)
2. Runtime: **Docker** (Dockerfile अपने आप detect होता है), Plan: **Free**
3. Environment Variables डालें: `AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL`
4. Deploy → URL मिलेगा

Groq key: https://console.groq.com → API Keys → Create API Key

---

## 🔐 Security

- API key सिर्फ Render के Environment Variables में रहती है; frontend कभी key नहीं देखता
- चैट में key शेयर हुई हो तो उसे rotate कर दें
- Uploaded files `/tmp` में ephemeral रहती हैं (redeploy पर मिट जाती हैं)

## License

MIT
