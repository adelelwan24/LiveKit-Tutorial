# Lesson 11: testing, evaluation and troubleshooting

## Three kinds of test
| Question | Tool | Needs |
|---|---|---|
| Do my tools, handoffs and rules work? | `uv run pytest` with `ScriptedLLM` | nothing |
| Does turn handling behave on real audio? | `tools/replay.py` scenarios | local models |
| Does it work over WebRTC? | `tools/caller.py` | a LiveKit server and a running agent |

## Behaviour tests
`session.run(user_input=...)` drives the agent in text. `tests/test_usecases.py` asserts on the events:
```python
result.expect.next_event().is_function_call(name="lookup_order")
```
`ScriptedLLM` decides the tool calls, so these tests check your code, not the model. To check that a real model follows the prompt, run the same pattern with a real LLM and `.judge(llm, intent=...)`. Those runs vary, so read failures before trusting either result.

## Comparing settings on identical audio
```powershell
uv run python tools/replay.py --lab 4 --all-variants --scenario backchannel --fake-llm
uv run python tools/compare.py --last 2
```
Change one setting at a time. Run a scenario more than once before concluding anything: latencies move between runs.

## Over a room
```powershell
& "$env:LOCALAPPDATA\livekit-tutorial\bin\livekit-server.exe" --dev   # terminal 1
uv run python labs/lab01_pipeline.py --stack local --fake-llm dev     # terminal 2
uv run python tools/caller.py --scenario barge_in                     # terminal 3
```
Start the caller only after the agent has printed `registered worker`. A room created earlier gets no agent.

`--all-variants` runs each variant in its own process. In a shared process, later runs measured about 0.2 s slower to transcribe on the local stack.

## Troubleshooting
| Symptom | Likely cause | Look at |
|---|---|---|
| Cuts the caller off mid-sentence | endpointing too short | `eot_prediction` events, `min_delay` / `max_delay` (lesson 3) |
| One sentence becomes two turns, locally | the transcript arrives after the turn closed | raise `min_delay` above the transcript delay |
| Slow to reply | end of turn, LLM or TTS | the per-turn metrics (lesson 6) |
| Stops on "mm-hmm" or noise | VAD barge-in | adaptive mode (Cloud), `min_duration`, `min_words` (lesson 4) |
| Words lost when interrupting early | echo warm-up, first 3 s of the first reply | `aec_warmup_duration` (lesson 4) |
| Agent interrupts itself | speakers feeding the microphone | headphones or echo cancellation |
| "event loop blocked" warnings | synchronous work on the loop | move it to a thread |
| `No LLM server answers` | no `LLM_API_KEY` and Ollama not running | [setup-local.md](setup-local.md) |
| Nothing happens in `dev` mode | agent and client use different servers or stacks | the `.env.cloud` / `.env.selfhost` file |

## Exercise
Add a scenario to `common/scenarios.py` for your own failure case, with an `expect` entry, and run it against two variants.
