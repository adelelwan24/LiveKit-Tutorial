# LiveKit Agents, hands on

VAD, turn detection, barge-in, tracing, metrics and tuning, on LiveKit Cloud and on a local stack, in English and Arabic. Built on `livekit-agents` 1.9.2.

## Start here
All commands run from the project root in PowerShell.

**1. Install** (once)
```powershell
uv sync
uv run python tools/download_models.py
```

**2. First run, no microphone or server**
```powershell
uv run python tools/replay.py --scenario question
```
Add `--fake-llm` to skip the LLM, or `--stack cloud` to use LiveKit Cloud.

**3. Talk to it in the terminal** (use headphones)
```powershell
$env:AGENT_STACK = "local"          # or "cloud"; AGENT_LANG = "ar" for Arabic
lk agent console labs/lab01_pipeline.py
```

**4. Talk in the browser and watch the timeline**, in three terminals:
```powershell
# 1. LiveKit server (local stack only)
& "$env:LOCALAPPDATA\livekit-tutorial\bin\livekit-server.exe" --dev
# 2. agent: wait for "registered worker"
uv run python labs/lab01_pipeline.py --stack local dev
# 3. dashboard
uv run python dashboard/server.py --stack local
```
Open <http://127.0.0.1:8765> and press **Start talking**.

Then read [lesson 0](docs/00-setup.md) and go in order. Setup details: [local](docs/setup-local.md), [Cloud](docs/setup-cloud.md).

## Lessons
[0 Setup](docs/00-setup.md) ·
[1 Pipeline](docs/01-pipeline.md) ·
[2 VAD](docs/02-vad.md) ·
[3 Turn detection](docs/03-turn-detection.md) ·
[4 Barge-in](docs/04-barge-in.md) ·
[5 Latency](docs/05-latency.md) ·
[6 Metrics](docs/06-metrics.md) ·
[7 Customization](docs/07-customization.md) ·
[8 Arabic](docs/08-arabic.md) ·
[9 Use cases](docs/09-use-cases.md) ·
[10 Phone and SIP](docs/10-phone-sip.md) ·
[11 Testing](docs/11-testing.md)

## Map
| Part | Where |
|---|---|
| Stack profiles (`local` / `cloud`) | `common/config.py` |
| Local Whisper and Piper plugins | `common/plugins/` |
| Per-turn tracer and timeline | `common/tracing.py`, `common/timeline.py` |
| Scripted caller scenarios | `common/scenarios.py` |
| Labs for lessons 1–5 and 7 | `labs/` |
| Support, tutor, data collection, phone | `usecases/` |
| Replay, room caller, run comparison | `tools/` |
| Dashboard | `dashboard/` |

## What has not been tried
- A real microphone and speakers, and `lk agent console`.
- Ollama. The local stack was tested with a hosted LLM and a fake one.
- Real phone calls: SIP trunk, keypad input, transfer and hang-up.
- On Cloud: `dev` mode, rooms and the dashboard button.

All measurements come from synthesized voices. Confirm settings on recordings of real callers, especially in Arabic.

## Tests
```powershell
uv run pytest
```
