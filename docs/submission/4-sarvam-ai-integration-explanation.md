# Sarvam AI Integration Explanation

## Overview
Sarvam AI provides the voice pipeline for KIRANA OS. Two models are used:

1. **Sarvam Saaras `saaras:v4`** — Speech-to-Text (STT)
2. **Sarvam Bulbul `bulbul:v3`** — Text-to-Speech (TTS)

Both are called from the FastAPI backend (`backend/voice.py`) via the `SarvamAI` client library. All API keys remain server-side; the frontend never sees Sarvam credentials.

## STT — Speech-to-Text

- **Model:** `saaras:v4`
- **Mode:** `transcribe` (not translate)
- **Language code:** `unknown` (auto-detection) or `hi-IN`, `en-IN`, `kn-IN`
- **Input:** mono 16-bit PCM WAV, 8000–48000 Hz, 0.15–30 seconds duration
- **Output:** `transcript` (string) + `language_code` (e.g., `hi-IN`, `en-IN`, `kn-IN`)
- **Auto-detection:** When `language_code='unknown'`, Saaras auto-detects the language among English, Hindi, and Hinglish code-mixing
- **Rate limit:** 429 responses are caught in `voice.py provider_call()` → user message: "Sarvam rate limit reached. Wait a moment, then retry or use text mode."
- **Auth error:** 401/403 → "Sarvam rejected the server credential. Check SARVAM_API_KEY; text mode is still available."
- **Timeout:** `TimeoutError` or 60s async timeout → "Sarvam timed out. Retry, or use text mode."

**Integration path (from repository):**
```
Browser MediaRecorder → WAV (16kHz mono 16-bit) → /api/voice/transcribe → Sarvam STT → text
                                    ↓
                              /api/agent/chat → Sarvam provider.complete()
                                    ↓
                              must return exactly one native agent__interpret_order tool call
```

## TTS — Text-to-Speech

- **Model:** `bulbul:v3`
- **Speaker:** `shubh` (warm), `ritu` (clear), `priya` (bright) — configurable via UI dropdown
- **Input text:** limited to 2500 characters per synthesis call
- **Output:** `audio` (base64-encoded WAV) + `mime_type: 'audio/wav'`
- **Audio parameters:** `speech_sample_rate=22050`, `codec='wav'`, `pace=0.98`, `temperature=0.55`, `enable_preprocessing=True`
- **Timeout:** 45-second client timeout + 60s `asyncio.wait_for` in `provider_call()`
- **Error handling:** Same categories as STT (429, 401/403, TimeoutError, other → descriptive message)

**Integration path:**
```
Agent reply text → /api/voice/synthesize → Sarvam TTS → base64 WAV → browser Audio element → playback
```

## Provider Wrapper (`backend/provider.py`)

- **`SarvamProvider()`** class — instantiated in `agent.py` line 31: `self.provider=provider or SarvamProvider()`
- **`complete(messages, max_tokens)`** — sends the conversation + `TOOL={agent__interpret_order}` to Sarvam
- **One native tool call per turn:** The model must return exactly one `agent__interpret_order` function call. If the model returns 0 or >1 calls, the agent raises `ValueError('Could not interpret the order. Please retry with products and quantities.')` (agent.py line 96)
- **Usage recording:** If the result contains `usage` fields, they are appended to `s['usage']` (session-scoped, limited to last 30 entries) and saved to `agent_sessions.usage` via `save()` (agent.py line 94)
- **Tool schema:** Defined in `intent.py` line 18 as `TOOL` dict with name `agent__interpret_order` and `Intent` model JSON schema. Discovered by MCP Hub on startup and stored as `billing__calculate_bill`, `inventory__check_stock`, etc. (mcp_client.py lines 44-48)

## Why Sarvam AI is used (not open-source STT/TTS)

- Sarvam Saaras provides Indian language support (English, Hindi, Hinglish, Kannada) out of the box with auto-detection.
- Sarvam Bulbul produces high-quality short replies (kirana store domain) with Indian speaker voices.
- The typed-intent adapter pattern (`agent__interpret_order`) only works when the provider returns a native tool call; Sarvam's compliance with this contract was verified in `scripts/test_sarvam.py`.
- One model completion per turn, at most 12 conversational MCP calls — this bounded usage fits the hackathon's "at most 12 MCP calls" constraint.

## Verified behaviors (from repository)

| Behavior | Source |
|---|---|
| STT auto-detects Hindi + Hinglish code-mixing | `voice.py` line 63: `language_code='unknown'` |
| TTS produces WAV audio at 22050 Hz, speaker `shubh` | `voice.py` line 79 |
| Model must return exactly one `agent__interpret_order` call | `agent.py` line 96: `if len(native)!=1 or native[0]['function']['name']!='agent__interpret_order'` |
| Provider usage recorded in `s['usage']` and DB | `agent.py` lines 94-95, `save()` |
| Text mode available when STT/TTS fail | `voice.py` line 17-18; `voice.tsx` line 492 "Credentials stay server-side" |
| Sarvam API key from `.env`, never in frontend | `db.py` line 9: `load_dotenv()`; `voice.py` line 16: `os.getenv('SARVAM_API_KEY','')` |
| Rate-limited with 60s timeout + 429 handling | `voice.py` lines 21-29 |

## What Sarvam does NOT do

- The model never checks stock, never computes prices, never commits orders, never adjusts inventory. All business decisions are made by Python services.py called through genuine MCP tool execution.
- The model never sees confirmation tokens, idempotency keys, or database values. These are injected by the agent pipeline.
- If Sarvam is unavailable (no API key, rate limit, timeout), the system gracefully degrades: text input continues to work through the REST `/api/agent/chat` endpoint; replies are shown as on-screen text; TTS fallback is omitted but the conversation continues.

## Language support

| Language | STT code | TTS code | Notes |
|---|---|---|---|
| English | `en-IN` | `en-IN` | Default; Saraas auto-detects Hindi/Hinglish scripts |
| Hindi | `hi-IN` | `hi-IN` | Devanagari script |
| Hinglish | auto-detected | auto-detected | Code-mixed Latin script (e.g., "2 Maggi, ek doodh") |
| Kannada | `kn-IN` | `kn-IN` | Supported per `detectLanguage()` in voice.tsx: `[\u0c80-\u0cff]` |

## Summary

Sarvam AI is the voice I/O layer. It STT-transcribes the shopkeeper's or customer's language, the agent routes exactly one native tool call to Python business logic, and TTS synthesizes the verified reply. The model never makes business decisions. All data (product IDs, prices, stock, customer history) comes from MCP → SQLite. If Sarvam is down, text mode keeps the system functional.