# Lesson 10: phone calls over SIP

> **What has been tested:** the agent's tools and keypad buffer (offline), and recognition of 8 kHz phone-quality audio through the replay tool. **No real call has been placed.** The trunk, dispatch rule, transfer and hang-up steps follow LiveKit's documentation and have not been run.

## Concept
```mermaid
flowchart LR
  P[phone] --> C[SIP provider / number] --> T[inbound trunk] --> D[dispatch rule] --> R[room] --> A[agent]
```
A call becomes a normal room participant of kind `SIP`, so the whole pipeline of lessons 1–6 applies. What changes is the audio: 8 kHz, compressed, often noisy, sometimes with echo.

## Lab without a phone
```powershell
uv run python tools/replay.py --usecase phone --scenario phone_quality --fake-llm
uv run python tools/replay.py --usecase phone --scenario noise --fake-llm
```
`phone_quality` sends the question through an 8 kHz mu-law codec (`common/scenarios.py`).

## Tuning for phone audio (`usecases/phone.py`)
| Setting | Value | Why |
|---|---|---|
| VAD `activation_threshold` | 0.6 | fewer false starts on line noise |
| `interruption.min_duration` | 0.6 s | a click or breath should not stop the agent |
| instructions | one short sentence | long answers are hard to follow on a phone |

These are starting points. Tune them on recordings of your own calls, placed in `fixtures/custom/`.

## Real calls (LiveKit Cloud, may cost money)
1. Get a number: a LiveKit phone number (no trunk needed) or a SIP provider.
2. For a provider, edit `docs/sip/inbound-trunk.json` with your number, then `lk sip inbound create docs/sip/inbound-trunk.json`. `krisp_enabled` turns on noise cancellation on the trunk.
3. Route calls to rooms: `lk sip dispatch create docs/sip/dispatch-rule.json`.
4. Start the agent: `uv run python usecases/phone.py --stack cloud dev`
5. Call the number.

## Keypad, transfer, hang-up
- **DTMF:** the room emits `sip_dtmf_received`. `KeypadBuffer` collects digits until `#`. Use it when speech fails: account numbers, noisy lines.
- **Transfer:** set `TRANSFER_TO=tel:+...` in your env file. The destination is read from configuration only. Never let the model or the caller choose it, or your trunk can be used to run up call charges.
- **Hang-up:** `end_call` waits for the goodbye to finish playing, then deletes the room.

## Outbound calls
Created with `lk.sip.create_sip_participant` and an outbound trunk. The SDK turns echo warm-up off for outbound calls. Check the rules on consent and calling hours where you operate before dialling anyone.

## Cloud vs Local
Cloud includes SIP. Self-hosted LiveKit needs the separate SIP service, which in turn needs Redis; see <https://docs.livekit.io/transport/self-hosting/sip-server/>. It is not set up here.

## Exercise
Record yourself on a real phone, save it as `fixtures/custom/en/question.wav` (16-bit WAV), and compare `--usecase phone` with `--variant sdk-defaults`.
