# Lesson 0: setup

Pick a stack. Every lab, tool and use case takes `--stack local|cloud` and `--lang en|ar`, or the variables `AGENT_STACK` and `AGENT_LANG`.

| | Local | Cloud |
|---|---|---|
| Guide | [setup-local.md](setup-local.md) | [setup-cloud.md](setup-cloud.md) |
| Speech to text | faster-whisper (not streaming) | Deepgram Nova-3 (streaming) |
| LLM | OpenRouter or Ollama | LiveKit Inference |
| Text to speech | Piper | Cartesia Sonic |
| Turn detector | `v1-mini`, on CPU | `v1` |
| Barge-in | VAD | adaptive |
| Cost | none, unless the LLM is hosted | counts against your plan |

## Four ways to run a lab
| Way | Command | Good for |
|---|---|---|
| Replay | `uv run python tools/replay.py --lab 3 --variant vad --scenario pause --fake-llm` | repeatable comparisons; no microphone or server |
| Console | `lk agent console labs/lab01_pipeline.py` | talking to it |
| Browser | server + `... dev` + `uv run python dashboard/server.py` | talking and watching the timeline |
| Scripted caller | server + `... dev` + `uv run python tools/caller.py --scenario pause` | testing through WebRTC |

With `lk agent console`, choose the variant through the environment:
```powershell
$env:AGENT_VARIANT = "patient"
```
List a lab's variants with `uv run python labs/lab03_turn_detection.py --list`.

`--fake-llm` (or `AGENT_FAKE_LLM=1`) replaces the model with one that repeats what it heard. Use it to study the audio side without an LLM or its cost.

## Lessons
1. [The pipeline](01-pipeline.md)
2. [Voice activity detection](02-vad.md)
3. [Turn detection](03-turn-detection.md)
4. [Barge-in](04-barge-in.md)
5. [Latency](05-latency.md)
6. [Metrics](06-metrics.md)
7. [Customization](07-customization.md)
8. [Arabic](08-arabic.md)
9. [Use cases](09-use-cases.md)
10. [Phone and SIP](10-phone-sip.md)
11. [Testing and troubleshooting](11-testing.md)
