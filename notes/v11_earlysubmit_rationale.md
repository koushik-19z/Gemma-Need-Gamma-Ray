# v1.1 early-submit — submission record & rationale (2026-11-06)

**Submitted:** Kaggle ref **58045496** · 2026-11-06T04:33:54Z · status `pending`
**Vehicle:** notebook `koushikrudra/gemma4-v1-1-early-submit` version 1
(`scriptVersionId=366159732`, output `submission.zip`, file-set sha256
`484c94da8aa2785a8ca4a120bddaa78158e19464ead1e196be2b87eece4ded53`)
**Daily slot used:** Nov 6 (UTC) — the only one; queue ~12–14 h → score expected late Nov 6 / Nov 7.

## 1. What was submitted

`submission_v11/` = the **Oct 9 v1 winner bundle (public 0.18, team best) with exactly
one change**: step 5 of `prompts/coder.md` replaced by a **SUBMIT EARLY** rule.

- **The audited gap it targets:** clean-71 trace audit → 27/41 failures died at the
  budget wall, and **11 of 18 wall deaths already held a working patch in the tree**
  but kept exploring until timeout. v1's own line *"Never call submit_patch before the
  fix is complete"* invites exactly that churn.
- **The new rule:** "complete" = implements the described behaviour + compiles +
  nothing tested got worse → submit at once; no polishing/refactoring/docs after a
  working fix; and **always** `submit_patch` when the budget expires (the working tree
  is graded on timeout anyway).
- **Untouched on purpose** (each of these burned a submission when changed):
  sampling T 0.3 / top_p 0.95 / 6144 out / no thoughts / **no seed**;
  eval 600 s / 60 calls / 4.5 min / 150 turns; LlmAgent root with 9 tools + read-only
  analyzer sub-agent; all hard rules.

## 2. Evidence table (why this and not anything else)

| Candidate (date) | Delta vs anchor | Public | Lesson |
|---|---|---|---|
| **v1 anchor (Oct 9)** | — | **0.18** | plateau champion; draws 0.15/0.15 later |
| public baseline leoprovorov (10 public draws) | different harness | mean 0.166 | high run-to-run variance |
| v2 budget-discipline (Nov 3) | v1 prompt rewritten + seed 42 + T 0.2 | **0.06** | prompt rewrites wreck a 31B agent |
| g1 budget-clock (Nov 5) | budget-clock ladder prompt | **0.12** | same direction, same damage |
| B1 baseline+hygiene (Nov 5) | public baseline + hygiene rule | 0.12 | baseline not obviously better than v1 |
| local 71-task A/Bs (Oct–Nov) | every prompt variant | ~42% each | local A/B cannot separate these configs |

Only audited failure mode never addressed cleanly: **churn after the patch is in
hand**. v1.1 is the minimal-delta attack on it.

## 3. Explicitly rejected for this slot

- **seed 42 / T 0.2** — confounded with the 0.06 disaster; unproven alone.
- **Longer per-task budget (8 min)** — risks the 12 h envelope at 120-task scale;
  v1's 4.5 min envelope is proven safe.
- **LoRA adapters** — host: canary-test adapters on current scorer wheels (v31)
  first; not a same-day move. This is the *next* big lever (+2 to +8 EV).
- **Thinking mode** — ≈2 min per 4k thought at 31–39 tok/s; that is the budget.

## 4. Decision rule after the score lands

- ≥ 0.20 → the lever works; next: v1.2 = v1.1 + adapter canary (if a canary pass
  exists) or + one more micro-rule (read-economy).
- 0.15–0.18 → treat as variance; re-submit v1.1 unchanged once to sample the
  distribution before concluding.
- < 0.15 → revert to byte-identical v1 anchor for a calibration draw.

## 5. Reproduce

1. `kaggle_notebook/gemma4-v11-earlysubmit.ipynb` + `kernel-metadata-v11.json` →
   `kaggle kernels push -p kaggle_notebook` (kernel: `koushikrudra/gemma4-v1-1-early-submit`).
2. Wait for `kaggle kernels status` → COMPLETE, then submit via API:
   `competition_submit_code(file_name="submission.zip", kernel="koushikrudra/gemma4-v1-1-early-submit", kernel_version=<n>)`.
3. `tools/v11_build_submit_pipeline.ipynb` = full local pipeline (build → validate →
   quota guard → submit) with the Nov 6 receipts as outputs.
