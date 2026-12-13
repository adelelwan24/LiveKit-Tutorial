# Lesson 5: latency and preemptive generation

## Concept
The reply delay is what happens between your last word and the agent's first sound.

```mermaid
gantt
  title One turn, local stack (approximate, ms)
  dateFormat x
  axisFormat %S.%L
  section Without preemptive generation
  Waiting to close the turn   :0, 800
  LLM first token             :800, 1600
  TTS first byte and playback :1600, 1720
  section With preemptive generation
  Waiting to close the turn   :0, 800
  LLM first token             :450, 1250
  TTS first byte and playback :1250, 1360
```

The turn cannot close before the endpointing delay. With **preemptive generation** the LLM starts as soon as a transcript exists, while the session is still waiting. If you say more, that request is thrown away and a new one starts.

| Option | Default | Effect |
|---|---|---|
| `preemptive_generation.enabled` | `True` | the LLM starts early |
| `preemptive_generation.preemptive_tts` | `False` | speech synthesis starts early too |
| `preemptive_generation.max_speech_duration` | 10 s | longer utterances are not anticipated |
| `preemptive_generation.max_retries` | 3 | attempts per turn |

The price is wasted requests, which you pay for with a hosted LLM or TTS.

## Lab
The lab replaces the LLM with a fake one that takes 0.8 s to answer, so the effect is easy to see and repeatable.
```powershell
uv run python tools/replay.py --lab 5 --all-variants --scenario question --fake-llm
```

## Measured
Local stack, idle machine, three runs per variant, each in its own process.

| Variant | Transcript | End of turn | LLM first token | Reply delay |
|---|---|---|---|---|
| `default` | ~440 ms | ~800 ms | ~810 ms | **1.34–1.37 s** |
| `preemptive-tts` | ~435 ms | ~800 ms | ~810 ms | 1.35–1.36 s |
| `no-preemptive` | ~455 ms | ~800 ms | ~805 ms | **1.72–1.75 s** |

- Preemptive generation saved about 0.37 s: the time between the transcript arriving and the turn closing.
- Preemptive TTS changed nothing measurable here, because Piper's first audio takes only about 0.1 s. It is worth testing with a slower TTS.
- The fake LLM's delay is fixed. A real model's time to first token varies, and was 1.2–1.5 s from this machine through OpenRouter.

## Reading the trace
The parts overlap, so they do not add up to the reply delay. In the `default` row, 800 ms of waiting plus 810 ms of LLM is more than the 1.36 s total.

## Where to look for time
1. **End of turn.** Usually the largest part you control (lesson 3).
2. **LLM first token.** Model size and distance; prompt and history length.
3. **TTS first byte.** The length of the first sentence.
4. **Transcript.** A streaming STT delivers it while you are still speaking.

## Cloud vs Local
A single Cloud run with a synthesized question measured: transcript 352 ms, end of turn 480 ms, LLM first token 669 ms, TTS first byte 262 ms, reply 1.36 s. One run is an illustration, not a benchmark, and it used a real LLM, so do not compare it line by line with the table above.

## Exercise
Change `fake_ttft` in `labs/lab05_latency.py` to 0.3 and then 2.0. When does preemptive generation stop helping by the full 0.37 s, and why?
