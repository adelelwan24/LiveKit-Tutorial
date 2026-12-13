# Lesson 9: use cases

Each script in `usecases/` has a tuned `default` profile and an `sdk-defaults` profile to compare it with.

```powershell
uv run python tools/replay.py --usecase tutor --variant sdk-defaults --scenario long_pause --fake-llm
uv run python usecases/support.py --stack local console
```

"SDK defaults" here means the use case adds nothing on top of the stack profile. The local profile already raises `min_delay` to 0.8 s (lesson 3).

## Choosing values
| Question about your callers | If yes | Knob |
|---|---|---|
| Do they stop to think or look things up? | wait longer | `max_delay`, `min_delay` |
| Do they say "mm-hmm" while listening? | ask for more before stopping | `min_words`, adaptive mode |
| Is the line noisy? | require clearer, longer speech | `activation_threshold`, `min_duration` |
| Must an action finish once started? | make it uninterruptible | `context.disallow_interruptions()` |
| Does one phase differ from the rest? | give that agent its own turn handling | `Agent(turn_handling=...)` |

## Customer support (`support.py`)
| Choice | Why |
|---|---|
| `min_duration` 0.6 | slightly fewer stops on short noises; real interruptions still work |
| `with_filler` on the order lookup | silence over 0.5 s sounds like a dropped call |
| `ToolError` for an unknown order | the model can ask for the number again instead of inventing a status |
| `disallow_interruptions` when opening a return | talking over the agent must not cancel a write half way |
| handoff to `BillingAgent` | a smaller prompt per job |

With a real LLM through OpenRouter, "Where is order 1001?" called the tool, spoke the filler and answered. LLM first token was 1.5 s and the whole reply, including the 1.5 s simulated lookup, 5.7 s.

## Tutor or interviewer (`tutor.py`)
| Choice | Why |
|---|---|
| `min_delay` 1.2, `max_delay` 6 | answering takes thought |
| `min_words` 2 | one-word "mm-hmm" does not stop the tutor |
| `on_user_turn_completed` drops a backchannel | covers the case where the tutor finishes before your "okay" is committed |

A plain "yes" that answers a question is still a real turn, because the hook only drops words said **over** the agent.

Measured, local, one run each:

| Scenario | `default` | `sdk-defaults` |
|---|---|---|
| `backchannel` (tutor should keep talking) | pass | **fail**, stopped |
| `long_pause` (number stays in one turn) | pass | **fail** |
| `barge_in` (tutor should stop) | pass | pass |

In the `backchannel` run it was `min_words` that held "MMHoon" back. The hook is covered by the unit tests.

## Data collection (`data_collection.py`)
| Choice | Why |
|---|---|
| `min_delay` 1.0, `max_delay` 6 | dictation has long gaps |
| `save_phone` converts words to digits in code | models miscopy digits; `normalize_digits` does not |
| `ToolError` on 6 digits or a bad email | the agent asks again |
| `WrapUpAgent` with `max_delay` 2.5 | once dictation is over, waiting 6 s is just slow |

Measured, local, one run each:

| Scenario | `default` | `sdk-defaults` |
|---|---|---|
| `pause` (1.2 s) | pass | pass |
| `long_pause` (3 s) | pass | **fail** |

The cost of `max_delay` 6 is that a sentence the detector judges unfinished now waits 6 s for a reply.

## Phone (`phone.py`)
| Choice | Why |
|---|---|
| `activation_threshold` 0.6 | line noise |
| `min_duration` 0.6 | clicks and coughs |
| one-sentence replies | long answers are hard to follow on a phone |
| transfer target from `TRANSFER_TO` only | a model must never choose where a call goes |

The synthesized `phone_quality`, `noise` and `barge_in` fixtures gave **the same result for both profiles**. Treat 0.6 as a starting point to test on recordings of your real line, not as a proven improvement. See [lesson 10](10-phone-sip.md).

## Cloud vs Local
On Cloud, adaptive barge-in handles many backchannels by itself (lesson 4), and `min_words` works on interim transcripts. Locally, `min_words` only sees the transcript after you stop, so a real interruption takes effect late.

## Exercise
Pick the use case nearest to yours. Record three awkward moments from your own callers, put them in `fixtures/custom/en/` (names as in `common/scenarios.py`), and compare the two profiles.
