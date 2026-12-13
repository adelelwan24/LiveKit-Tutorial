# Lesson 4: barge-in

## Concept
Barge-in means the user talks while the agent talks. The agent must tell an **interruption** ("wait, stop") from a **backchannel** ("mm-hmm") and from noise.

```mermaid
flowchart TD
  A[speech while agent talks] --> B{long enough?<br/>min_duration, min_words}
  B -- no --> K[keep talking]
  B -- yes --> M{mode}
  M -- adaptive --> N{model: real interruption?}
  N -- no --> K
  N -- yes --> P[pause]
  M -- vad --> P
  P --> T{any transcript within<br/>false_interruption_timeout?}
  T -- yes --> S[stop, take the new turn]
  T -- no --> R[resume speaking]
```

| Option in `interruption` | Default | Meaning |
|---|---|---|
| `enabled` | `True` | can the agent be interrupted at all |
| `mode` | best available | `adaptive` (LiveKit Cloud) or `vad` |
| `min_duration` | 0.5 s | speech needed to count |
| `min_words` | 0 | words needed to count; needs a transcript |
| `resume_false_interruption` | `True` | continue if nothing was actually said |
| `false_interruption_timeout` | 2 s | how long to wait before deciding that |

For one action that must not be cancelled, use `context.disallow_interruptions()` in the tool (lesson 9).

## The echo warm-up
During the first **3 s of the agent's first reply** the session ignores interruptions, and the STT receives silence, so that the agent's own echo cannot stop it. The words are lost, not delayed. Set `aec_warmup_duration=None` if your audio path already cancels echo. Outbound SIP calls skip the warm-up.

## Lab
```powershell
uv run python tools/replay.py --lab 4 --all-variants --scenario barge_in --fake-llm
uv run python tools/replay.py --lab 4 --all-variants --scenario backchannel --fake-llm
uv run python tools/replay.py --lab 4 --all-variants --scenario early_barge_in --fake-llm
```

## Measured
Local stack (VAD barge-in), English, one run each. **Stopped after** is how long the agent kept talking once you started.

| Variant | `barge_in`: stopped after | `backchannel`: kept talking? | `early_barge_in` (1 s into the reply) |
|---|---|---|---|
| `default` | 450 ms | no | stops after 1.8 s, words lost |
| `sensitive` (0.2 s) | **190 ms** | no | 1.9 s |
| `strict` (1.2 s) | 1.2 s | no | 1.8 s |
| `no-warmup` | 440 ms | no | **440 ms**, words kept |
| `min-words` (3) | 3.0 s | **yes** | did not stop |
| `no-resume` | 510 ms | no | 1.9 s |
| `off` | never | yes | never |

- With VAD alone, "mm-hmm" is indistinguishable from "stop". Even `strict` stopped.
- Resuming does not help here: Whisper transcribed the sound ("MMHUN"), so it counted as real speech.
- `min-words` passes the backchannel, but Whisper gives no interim transcripts, so real interruptions take effect only after you finish.

## Reading the trace
| Event | Meaning |
|---|---|
| `overlapping_speech` | adaptive mode's verdict, with its probability |
| `false_interruption` | the pause was judged false; `resumed` says whether it continued |
| `message` (assistant) `interrupted: true` | the reply was cut, and holds only what was actually heard |

## Cloud vs Local
Adaptive mode needs LiveKit Cloud. One run each, synthesized voice:

| Scenario | Result |
|---|---|
| `backchannel`, English | kept talking |
| `backchannel`, Arabic | **stopped**: the sound was judged an interruption (probability 0.66) |
| `barge_in`, English | stopped (probability 0.76) |

So adaptive mode helps and is not infallible. Test it in your language with your callers. These runs also logged some "transport latency is too high" and "final transcript not received" warnings.

## Exercise
Choose a variant for a noisy call center and one for a quiet tutoring app. Which column of the table did you trade away in each?
