# Lesson 8: Arabic

Add `--lang ar` to any replay or agent command, or set `AGENT_LANG=ar`.

```powershell
uv run python tools/replay.py --lang ar --lab 3 --all-variants --scenario pause --fake-llm
uv run python tools/replay.py --lang ar --lab 4 --variant min-words --scenario backchannel --fake-llm
```

## What changes
| Stage | Local | Cloud |
|---|---|---|
| STT | Whisper `small`, `language="ar"` | Deepgram Nova-3, `ar` |
| TTS | Piper `ar_JO-kareem` | Cartesia Sonic, `ar` |
| Turn detector | `v1-mini`, threshold 0.26 | `v1` |
| Prompts and greetings | written in Arabic, asking for Arabic replies | same |

## Measured
Local stack, synthesized MSA voice, one run each.

| Scenario | Variant | Result |
|---|---|---|
| plain question | `default` | correct transcript, one turn |
| `barge_in` | `default`, `strict` | stopped |
| `pause` 1.2 s | `default` | **split into two turns** (English stayed whole) |
| `pause` 1.2 s | `dynamic` | **split** |
| `pause` 1.2 s | `patient` | one turn, all digits |
| `backchannel` "تمام" | `default` | **stopped**, heard as "حسناً" |
| `backchannel` "تمام" | `min-words` | kept talking |

The pause split because the detector scored "رقم هاتفي هو" as finished (0.42 against 0.26). **Do not copy English settings to Arabic**: start from `patient` for anything dictated.

## Transcripts are not clean
Whisper `small` made small errors on clear speech: "رقم هاتفيه" for "رقم هاتفي هو", "عاصمة مصة" in one run. A larger model (`WHISPER_MODEL=medium`) may help and will be slower. That trade was not measured.

## Matching text
The same word arrives with different spellings. `common/text.py` handles this:
- `normalize_arabic`: removes diacritics and unifies alef forms.
- `normalize_digits`: "خمسة", "٥" and "5" all become `5`. It handles digits said one at a time, not "خمسة وعشرين".
- `is_backchannel`: تمام، حسنا، طيب، ايوه، نعم and similar.

Keep this in code. Do not rely on the model to copy a phone number correctly.

## Dialects and code-switching
The fixtures are Modern Standard Arabic. **Egyptian, Gulf and Levantine speech, and Arabic mixed with English, were not tested.** Dialect changes the words you should treat as backchannels, the pauses people make and the STT error rate. Record real samples into `fixtures/custom/ar/` (names as in `common/scenarios.py`) and rerun the tables above.

The local voice has a Jordanian label and reads MSA. Judge both voices by ear; no quality claim is made here.

## Exercise
Record "ماشي" and "أيوه" in your own dialect as the backchannel clip. Does `is_backchannel` catch what the STT writes? If not, add the spelling.
