# Lesson 3: turn detection and endpointing

## Concept
VAD hears silence. Turn detection decides what the silence **means**: has the user finished, or are they thinking?

```mermaid
flowchart TD
  S[VAD: speech ended] --> D{turn detector:<br/>probability finished}
  D -- above threshold --> A[wait min_delay]
  D -- below threshold --> B[wait max_delay]
  A --> C{speech again?}
  B --> C
  C -- no --> E[turn committed, reply]
  C -- yes --> S
```

| `turn_detection` | Decides by | Use when |
|---|---|---|
| `inference.TurnDetector` | a model listening to the audio | the normal choice |
| `"vad"` | silence only | the detector does not cover your language |
| `"stt"` | the STT's end of speech | your STT has good endpointing |
| `"manual"` | your code | push-to-talk, forms |

| `endpointing` | SDK default with the detector | Local profile |
|---|---|---|
| `min_delay` | 0.3 s | **0.8 s** |
| `max_delay` | 2.5 s | 2.5 s |
| `mode` | `fixed` | `fixed` |

Without the streaming detector the SDK's defaults are 0.5 s and 3 s. The local profile waits longer because Whisper returns the transcript about 0.5 s after you stop. With a shorter wait the turn can close before the words arrive.

`mode: "dynamic"` adjusts the delay to the pauses it has seen in this conversation.

## Lab
```powershell
uv run python tools/replay.py --lab 3 --all-variants --scenario pause --fake-llm
uv run python tools/replay.py --lab 3 --all-variants --scenario long_pause --fake-llm
uv run python tools/replay.py --lab 3 --variant manual --scenario push_to_talk --fake-llm
```

## Reading the trace
`eot_prediction` shows the decision. From the `pause` scenario:
```
"My phone number is"   probability 0.18   threshold 0.25   endpointing_delay 2.5
"... 555-1234"         probability 0.98   threshold 0.25   endpointing_delay 0.8
```
The first half looks unfinished, so the session waits `max_delay` and the 1.2 s pause fits inside it.

## Measured
Local stack, English, one run each. "Kept" means one turn that still contains the number.

| Variant | `pause` 1.2 s | `long_pause` 3 s | `push_to_talk` 2 s | Reply delay on `pause` |
|---|---|---|---|---|
| `default` | kept | lost | kept | 1.2 s |
| `vad` | lost | split | split | 0.9 s |
| `stt` | lost | split | split | 0.9 s |
| `eager` (0.3 s) | split | lost | split | 0.5 s |
| `patient` (1.5 / 6 s) | kept | **kept** | kept | 1.7 s |
| `dynamic` | kept | lost | kept | 1.1 s |
| `manual` | n/a | n/a | kept | 1.4 s |

- The fast rows are fast because they answered half a sentence.
- `patient` is the only automatic setting that survived 3 s, and it adds about half a second to every reply.
- `manual` produces nothing without push-to-talk: the microphone stays closed until `start_turn`.
- "lost" with a single turn means the digits were spoken during the echo warm-up (lesson 4).

`default` handles `push_to_talk` here without any button, because its pause fits inside `max_delay`.

## Push-to-talk
With `turn_detection="manual"` the client calls two RPC methods, `start_turn` and `end_turn` (`common/lab.py`). The dashboard's **Hold to talk** button and `tools/caller.py` use them.

## Cloud vs Local
Cloud uses the `v1` detector and the SDK's 0.3 s minimum, because its STT streams. So `eager` changes nothing on Cloud. Local uses `v1-mini` on the CPU, which runs without Cloud credentials and supports Arabic. These tables were not repeated on Cloud.

## Exercise
Find the smallest `max_delay` that keeps your own dictation in one turn. Then decide whether every caller should pay for it, or only one agent (`Agent(turn_handling=...)`, lesson 9).
