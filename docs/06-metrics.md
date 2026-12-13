# Lesson 6: metrics, and turning them into a diagnosis

## Three levels
| Level | Where it comes from | Answers |
|---|---|---|
| Per turn | `ChatMessage.metrics`, on `conversation_item_added` | how did this exchange feel? |
| Per request | each plugin's `metrics_collected` | which call was slow? |
| Per session | `session_usage_updated` | what did it consume? |

The session-wide `metrics_collected` event is deprecated. The per-plugin events are not.

## Per-turn fields
| Field | On | Meaning |
|---|---|---|
| `transcription_delay` | user | end of speech → transcript |
| `end_of_turn_delay` | user | end of speech → turn committed |
| `on_user_turn_completed_delay` | user | your hook's time |
| `llm_node_ttft` | agent | LLM time to first token |
| `tts_node_ttfb` | agent | TTS time to first audio |
| `e2e_latency` | agent | user stopped → agent speaking |
| `started_speaking_at`, `stopped_speaking_at` | both | timestamps |

`e2e_latency` is **not** the sum of the others. The LLM can start before the turn is committed (lesson 5), so the parts overlap.

The comparison tool adds one number of its own, **stopped after**: how long the agent kept talking once the user started talking over it.

## Lab
```powershell
uv run python tools/replay.py --scenario barge_in --fake-llm
uv run python tools/compare.py --last 1
uv run python dashboard/server.py --stack local
```

## Diagnosis
| You see | Check | Change |
|---|---|---|
| high `end_of_turn_delay` | `eot_prediction`: a low probability means it waited `max_delay` | endpointing |
| high `transcription_delay` | STT model and device | smaller Whisper, GPU, or a streaming STT |
| high `llm_node_ttft` | model size, prompt and history length | smaller model, preemptive generation |
| high `tts_node_ttfb` | first sentence length, CPU load | shorter first sentences |
| `false_interruption` events | what triggered them | lesson 4 |

Compare the middle of several runs, not single values. On this machine the same sentence took Piper anywhere from under 100 ms to several seconds when other work was competing for the CPU.

## Beyond this tutorial
LiveKit Agents emits OpenTelemetry spans. Call `livekit.agents.telemetry.set_tracer_provider` before `session.start` to send them to Langfuse or any OTLP collector. This is not set up or tested here.

## Cloud vs Local
Same fields. LiveKit Cloud also records per-session insights in its console. The local stack turns recording off (`record=False`).

## Exercise
Make the agent slow on purpose (add `await asyncio.sleep(1)` to `on_user_turn_completed` in lab 7) and find where it shows up.
