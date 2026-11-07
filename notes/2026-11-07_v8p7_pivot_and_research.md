# 2026-11-07 emergency pivot — research findings & v8-7min submission

**Submitted:** Kaggle ref **58078857** · 2026-11-07T04:21Z · pending · notebook
`koushikrudra/gemma4-v8-7min` v1 (file-set sha256
`da4f8a9821a3c0afb4e304431bb6dbe0919bf2824c43907d6bd09fa690d05567`)

## 1. Diagnosis: why every November submission collapsed

| Date | Config family | Score |
|---|---|---|
| Oct 9–27 | v1: thinking OFF, T0.3, 60 calls, 4.5 min, analyzer sub-agent | 0.18 / 0.17 / 0.15 / 0.15 / 0.15 |
| Nov 3 | v2: same + prompt rewrite + seed | **0.06** |
| Nov 5 | g1 budget-clock | **0.12** |
| Nov 5 | B1 = public baseline + hygiene | **0.12** |
| Nov 6 | v1.1 = v1 + SUBMIT-EARLY rule (one paragraph) | **0.08** |

One paragraph cannot cost 6 tasks (2σ). The v1 family itself is the problem:

- **Thinking mode is the field's baseline and we ran without it.** Community ablation
  on 129 tasks (hitarthjain0): thinking-off halves resolution, 48 → 23 tasks.
  Every top public notebook sets `thinking_config: {thinking_budget: 4096, include_thoughts: true}`.
- All v1-family scores (0.18 etc.) were pre-Nov draws of an inferior family;
  the Nov regime (wheels v31, reasoning parser `gemma4`) exposed it.

## 2. Verified harness facts (HARNESS_README.md, re-read Nov 7)

- Allowed models: exactly 4 (`gemma-4-31b/12b/e4b/e2b-it-qat-w4a16-ct`). **31b is the
  max — no newer model exists.** The thread-748287 "new model" is not submittable.
- `sample_submission` adapters are **mathematical no-ops** (lora_B 100% zeros,
  217,672 B, r=4, layer 0 only) — wiring demo only. Real adapters must be trained.
- eval_config keys: timeout_seconds / max_tool_calls / max_time_minutes / max_turns.
  Scorer-fixed: verify pytest timeout 300 s, stdout 5000 chars, file reads 150 lines.
- **No total-run time limit in the harness** — but the 12 h notebook runtime bound is
  real: community evidence (alexust): 8-min caps sometimes → *no score at all*;
  7-min cap = ~40 min margin, cost ≤ 1 task/30.
- `submit_patch()` and `get_status()` are free (not counted). Safety net: even without
  submit_patch the harness auto-grades a non-empty `git diff`.
- Protected files (tests/conftest/pytest.ini/pyproject/…) auto-stripped before grading.
- write_file parse-fail ≈ 14% of calls vs heredoc 0% (7,901-call forensics).
- ~28% of all runs end with NO patch (Gluzdov 692-run census) → empty diff = 0.

## 3. The 0.24-family config (what we just submitted)

Byte-identical to honghanhhh "gemma-4-baseline-lb-0-24" ≡ victorzhong v8 ≡ kawh1111
(measured draws 0.12 / 0.17 / 0.24; davis0178 v19 variant 0.22; T8 0.20):

```yaml
# configs/sampling.yaml
temperature: 0.2
top_p: 0.95
max_output_tokens: 8192
thinking_config:
  thinking_budget: 4096
  include_thoughts: true
# eval_config.yaml  (OUR ONLY CHANGE: 8 -> 7 min)
evaluation: {timeout_seconds: 240, max_tool_calls: 28, max_time_minutes: 7, max_turns: 80}
```
9 tools, no analyzer, no adapters; 6,985-char call-plan prompt (edit by call 12,
heredoc fallback, parallel-impl rule, /tmp scratch, git-status check). Our diff:
`max_time_minutes: 8 → 7` + prompt "8 minutes" → "7 minutes". Nothing else.

## 4. What this is NOT (no fake hope)

- Family mean ≈ 0.18, tail 0.24, σ ≈ ±3 tasks. **0.28–0.30 is not reachable by any
  verified config today** — the public LB top is ~0.24–0.25. Anyone promising 0.30
  from a prompt change is guessing.
- Path to 0.28+ (next days, in EV order):
  1. Land this family (today) → re-draw once if < 0.15 (variance sampling).
  2. **Train a real LoRA** (r16, q/o/v_proj, SFT on rejection-sampled self-trajectories
     from the 71-task local set; adapters <3 GiB total; canary first). WIN_PLAN EV +2..+8.
  3. A/B the unproven public bets one per day: top_k 64 (leoprovorov 11-06, T1.0),
     temp 0.4 (davis 0.22), boristown's 5-tool + LoRA + 3-tier bailout (11-07).
  4. Team merger before Nov 25 if a 0.22+ team will have us.
- Local GPU verification of candidates (4×L4 via Kaggle notebook, team's
  `run_template.py`) remains the only way to test >1 config per day — set it up
  before spending more daily slots on prompt guesses.
