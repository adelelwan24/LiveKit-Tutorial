# Setup: LiveKit Cloud stack

Models run through LiveKit Inference: Deepgram Nova-3 (speech to text), Gemma 4 31B (LLM), Cartesia Sonic 3.5 (text to speech), the full `v1` turn detector and adaptive barge-in.

> **Tested lightly**, to save allowance: a few replayed runs with synthesized voice (a question in English, backchannels in English and Arabic, a barge-in in English). `dev` mode, rooms, the dashboard button and a real microphone have not been tried on Cloud.

This copy already has a `.env.cloud`, so start at step 3. To set it up again:

1. Sign in once (opens a browser): `lk cloud auth`
2. Write your project's keys to the file this stack reads:
   ```powershell
   lk app env --write --destination .env.cloud
   ```
3. Talk to the agent:
   ```powershell
   $env:AGENT_STACK = "cloud"; $env:AGENT_LANG = "en"    # or "ar"
   lk agent console labs/lab01_pipeline.py
   ```
   Or join from the Cloud playground: `uv run python labs/lab01_pipeline.py --stack cloud dev`

## Without a microphone
```powershell
uv run python tools/replay.py --stack cloud --scenario question
```
No local server is needed for this stack. For the dashboard, run the agent with `--stack cloud dev` and `dashboard/server.py --stack cloud`.

## Keys
Inference usage counts against your plan's allowance. Never commit `.env.cloud`. This folder syncs to OneDrive, so the key files are copied there too: rotate a key that has been pasted into a chat or shared.
