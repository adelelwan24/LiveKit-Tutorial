# Lesson 7: customization

## Concept
There are three levels. Use the highest one that does the job.

| Level | Change | Example |
|---|---|---|
| Options | `turn_handling`, VAD parameters | lessons 2–5 |
| Hooks and nodes | code inside a turn | `labs/lab07_customize.py` |
| Plugins | a whole STT / LLM / TTS engine | `common/plugins/` |

```mermaid
flowchart LR
  A[audio] --> S[stt_node] --> H[on_user_turn_completed] --> L[llm_node] --> T[tts_node] --> O[audio out]
  L --> N[transcription_node] --> C[captions]
```

## Lab
```powershell
uv run python tools/replay.py --lab 7 --say "What is your SIP API?" --fake-llm
```
The warning line shows what the TTS was asked to say (`sip A P I`), while the trace keeps the original text. `tts_node` changes the sound, not the chat history.

## Hooks
- `on_enter` / `on_exit`: the agent becomes active or inactive. Greet, subscribe, unsubscribe.
- `on_user_turn_completed(turn_ctx, new_message)`: the last point before the LLM. Add context (lab 7), edit the message, or `raise StopResponse()` to stay silent (`usecases/tutor.py`). Time spent here is added to the reply delay and reported as `on_user_turn_completed_delay`.

## Per-agent turn handling and handoffs
An `Agent` can carry its own `turn_handling`. A tool that returns an `Agent` hands the conversation to it. `usecases/data_collection.py` uses both: patient endpointing during dictation, faster endpointing afterwards. Only `turn_detection`, `endpointing` and `interruption.enabled` / `mode` take effect at agent level.

## Tools
`usecases/support.py` shows:
- `ToolError` to tell the model what went wrong so it can recover,
- `context.with_filler(...)` to speak only when a tool is slow,
- `context.disallow_interruptions()` before an action that must not be cancelled half way.

## Writing a plugin
- **STT** that cannot stream: subclass `stt.STT`, declare `streaming=False`, implement `_recognize_impl`. The session adds a VAD-driven `StreamAdapter` (`common/plugins/local_whisper.py`).
- **TTS** that cannot stream: subclass `tts.TTS`, declare `streaming=False`, return a `ChunkedStream` that pushes PCM into the emitter. The session splits LLM text into sentences (`common/plugins/local_piper.py`).

Keep blocking model calls off the event loop (`asyncio.to_thread`). A blocked loop delays VAD and barge-in for every session in the process.

## Cloud vs Local
Hooks and nodes are identical. Plugins matter most locally; on Cloud, LiveKit Inference model strings replace them.

## Exercise
Add a `llm_node` override that logs how many messages are sent to the LLM on each turn. Keep calling `Agent.default.llm_node`.
