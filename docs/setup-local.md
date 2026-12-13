# Setup: local stack

faster-whisper (speech to text), Piper (text to speech), Silero VAD and the `v1-mini` turn detector run on your machine, and so does the LiveKit server. The LLM is any OpenAI-compatible API: a hosted one (OpenRouter is what this copy is configured for) or Ollama.

> With a hosted LLM the **text** of the conversation leaves your machine; audio does not. Use Ollama if nothing may leave.

## 1. Python dependencies and speech models
From the project root:
```powershell
uv sync
uv run python tools/download_models.py
```
Models go to `%LOCALAPPDATA%\livekit-tutorial\models`, outside OneDrive (about 0.6 GB with Whisper `small`).

## 2. The LLM
### A. Hosted (current setting)
Put these in `.env.selfhost`. A key switches the profile to the hosted service:
```
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_API_KEY=<your key>
LLM_MODEL=google/gemini-3.1-flash-lite
```
This is billed by the provider.

### B. Ollama, fully offline
Remove `LLM_API_KEY` and `LLM_BASE_URL`, install Ollama (or repair an old install) and pull a model. This path has not been run here.
```powershell
winget upgrade Ollama.Ollama      # or: winget install Ollama.Ollama
ollama pull qwen2.5:3b
```
Open a new terminal if `ollama` is not found. `qwen2.5:3b` is a starting point that handles Arabic and leaves GPU memory for Whisper on a 6 GB card. Change it with `OLLAMA_MODEL`. Any OpenAI-compatible server works through `LLM_BASE_URL`.

## 3. Talk to the agent (no LiveKit server needed)
Console mode connects your microphone and speakers straight to the agent:
```powershell
$env:AGENT_STACK = "local"; $env:AGENT_LANG = "en"    # or "ar"
lk agent console labs/lab01_pipeline.py
```
Use headphones: without echo cancellation the agent can hear and interrupt itself.

## 4. Without a microphone or without an LLM
`tools/replay.py` feeds audio into the same session in real time and writes the same trace:
```powershell
uv run python tools/replay.py --say "What is the capital of Egypt?"
uv run python tools/replay.py --fake-llm --say "My number is" --pause 1.2 --say "five five five"
uv run python tools/replay.py --lang ar --fake-llm --say "ما هي عاصمة مصر؟"
```
`--fake-llm` repeats the transcript back, so you can study the audio side without an LLM or its cost.

## 5. The LiveKit server (needed for rooms and the dashboard's talk button)
Already downloaded on the machine this was built on; start at step 3 there.

1. Download `livekit_<version>_windows_amd64.zip` from <https://github.com/livekit/livekit/releases> and compare its SHA-256 with `checksums.txt` on the same page (`Get-FileHash <file>`).
2. Unzip to `%LOCALAPPDATA%\livekit-tutorial\bin`.
3. Start it: `& "$env:LOCALAPPDATA\livekit-tutorial\bin\livekit-server.exe" --dev`
4. In a second terminal: `uv run python labs/lab01_pipeline.py --stack local dev`, and wait for `registered worker`.
5. In a third: `uv run python dashboard/server.py --stack local`, then open <http://127.0.0.1:8765> and press **Start talking**.

`.env.selfhost` already holds the fixed development keys (`devkey` / `secret`). They are only for a server bound to your own machine.

## Traces
Each run writes `traces/<time>-<name>.jsonl`, one event per line.
