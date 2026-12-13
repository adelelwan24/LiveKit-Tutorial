# Lesson 1: the pipeline end to end

## Concept
A **worker** (your Python process) registers with a LiveKit server. When someone joins a **room**, the server sends the worker a **job**. The job runs your entrypoint, which starts an **AgentSession** with an **Agent**.

```mermaid
sequenceDiagram
  participant U as User
  participant V as VAD
  participant S as STT
  participant D as Turn detector
  participant L as LLM
  participant T as TTS
  U->>V: audio
  V-->>S: speech started
  U->>S: audio
  V-->>S: speech ended
  S-->>D: transcript
  D-->>L: turn is over (after the endpointing delay)
  Note over L: may have started early (preemptive generation)
  L-->>T: text, sentence by sentence
  T-->>U: audio
  U->>V: speaks over the agent
  V-->>T: stop (barge-in)
```

## Lab
```powershell
uv run python tools/replay.py --scenario question --fake-llm
```

## Reading the trace
The console prints one block per turn:
```
USER  'What is the capital of Egypt?'
      transcript +524ms | end of turn +623ms | on_user_turn_completed 0ms
AGENT '...'
      LLM first token ... | TTS first byte ... | user-stopped -> agent-speaking ...
```
The same run is in `traces/*.jsonl`, one event per line. Follow one turn:

| Event | Meaning |
|---|---|
| `user_state` → speaking / listening | VAD heard speech start and end |
| `transcript` | the STT result |
| `eot_prediction` | the turn detector's probability that you have finished |
| `message` (user) | the turn was committed |
| `agent_state` thinking → speaking → listening | the reply |
| `message` (assistant) | what was said, and whether it was interrupted |

The dashboard draws the same turn as a timeline:
```powershell
uv run python dashboard/server.py --stack local    # http://127.0.0.1:8765
```

## Where it is in the code
- `common/config.py`: how a session is assembled for each stack.
- `common/lab.py`: the job entrypoint (`make_server`).
- `common/tracing.py`: the event subscriptions.

## Cloud vs Local
The flow is the same. On Cloud the STT streams, so `transcript` events with `final: false` arrive while you are still speaking. Locally there is one transcript, after you stop.

## Exercise
Run the `phone_quality` scenario and the `question` scenario, then compare them: `uv run python tools/compare.py --last 2`.
