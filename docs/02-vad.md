# Lesson 2: voice activity detection

## Concept
VAD answers one question for every short slice of audio: **is this speech?** It does not know words or meaning. This tutorial uses Silero, which runs on your CPU in both stacks.

Everything downstream listens to it: the STT segmentation (locally), the turn detector, endpointing and barge-in.

```mermaid
stateDiagram-v2
  direction LR
  Silence --> Speech: probability above activation_threshold for min_speech_duration
  Speech --> Silence: quiet for min_silence_duration
```

| Parameter | Default | Raise it and |
|---|---|---|
| `activation_threshold` | 0.5 | less noise counts as speech, and soft speakers may be missed |
| `min_speech_duration` | 0.05 s | clicks are ignored, and speech is noticed later |
| `min_silence_duration` | 0.25 s | short gaps stay inside one segment, and everything after it starts later |

The turn detector model refuses a `min_silence_duration` under 0.25 s.

## Lab
```powershell
uv run python tools/replay.py --lab 2 --all-variants --scenario pause --fake-llm
uv run python tools/vad_probe.py pause     # the segments VAD sees, without a session
```
The `pause` scenario is "My phone number is", 1.2 s of silence, then the digits.

## Measured
Local stack, English, one run each.

| Variant | One turn? | Number kept? | What happened |
|---|---|---|---|
| `default` | yes | yes | the detector scored the first half unfinished and waited |
| `strict` (threshold 0.85) | yes | yes | clear synthesized speech still passes |
| `short-silence` (0.1 s, turns by VAD) | yes | **no** | the turn closed in the pause; the agent started talking over the digits |
| `long-speech` (0.4 s) | yes | **no** | the first half scored "finished" (0.39 against a 0.25 threshold) and closed |
| `long-silence` (0.8 s) | **no** | **no** | the end of speech was reported late, so the turn closed before the digits were transcribed |

"One turn" with a lost number is the echo warm-up at work (lesson 4): the agent began replying during the pause, and for the first 3 s of its first reply the STT receives silence. Check the content, not only the turn count.

Two lessons from the table:
- A setting that looks safer (`long-silence`) made things worse, because VAD timing also moves the transcript.
- Change VAD only when the trace shows VAD is wrong. For turn timing, use endpointing (lesson 3).

## Reading the trace
`user_state` → `speaking` and → `listening` are the VAD's decisions. Compare their `t` with what you actually said:
```powershell
uv run python tools/compare.py --last 5
```

## Noise
The synthesized `noise` (hiss) and `cough` scenarios did not trigger the VAD at default settings. Real rooms are harder: record your own into `fixtures/custom/en/` before raising the threshold.

## Cloud vs Local
VAD is the same model in both. On Cloud the STT streams and hears the audio continuously, so VAD settings affect transcription less.

## Exercise
Find the highest `activation_threshold` that still hears you when you speak quietly. Use `vad_probe.py` on a recording of yourself.
