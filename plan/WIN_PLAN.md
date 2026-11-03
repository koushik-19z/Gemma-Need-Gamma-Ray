# WIN PLAN — Gemma 4 Developer Agent (updated 2026-11-04)

Owner: @acco-cyber · Team **Gemma Need Gamma Ray** · Kaggle account `koushikrudra`
Status: **rank 408 / 4505 teams, public score 0.18 (= 11 of 58 public tasks)** · 2 final picks due **Dec 2**
Companion bundle: `submission_v2/` (preflight-VERIFIED against scorer wheels adk_submission **0.2.13** / swegemma **0.2.11** / google-adk **1.36.1**, wheelhouse v31) · notebook: `kaggle_notebook/gemma4-swe-agent-v2-budget.ipynb` · zip sha256 `0ae871060d7b6a3cc9c72da06be52bd7548a61b22f2b60e6f747162d86b04849`

---

## 0. Deadline math (write it on the wall)

| Date | What |
|---|---|
| **Nov 12, 23:59 UTC** | Paper track deadline ($35k) — 8 days left |
| Nov 25, 23:59 UTC | Entry deadline + team-merger deadline |
| **Dec 2, 23:59 UTC** | Final submission deadline; 2 final picks due |

Budget reality: **1 submission/day, and only 1 submission may be PENDING at a time** (new limit). Queue is ~12-14 h, scoring run itself ~11 h → a slot effectively takes ~2 days to produce a public score. That leaves **~27 slots and realistically ~13-14 A/B cycles**. Never submit two experiments back-to-back; never re-submit while one is pending.

## 1. Where the field is (leaderboard snapshot, Nov 4, 4505 teams)

| Score | = tasks (of 58) | Teams | Meaning |
|---|---|---|---|
| 0.29 | 17 | 1 | Yurnero (host thread: "0.31 is pretty reachable") |
| 0.24 | 14 | 8 | current medal boundary (top-9) |
| 0.22 | 13 | 62 | top-71 |
| 0.20 | 12 | 286 | top-357 |
| **0.18** | **11** | **698** | **our rank 408; the consensus plateau** |
| 0.17 | 10 | 807 | mode of the field |
| 0.15 | 9 | 643 | September's best score |

Public LB = **exactly 58 tasks** (floor(n/58) reproduces the score lattice). Private LB ≈ 60 tasks from private, unseen repos, **single run, no seed averaging** (host-adjacent answer in 754295; Yurnero: "making your solution stable is one of the intended challenges"). Medals: gold = top 10 (0.22+), silver = top 5% (225th ≈ 0.20), bronze = top 10% (450th ≈ 0.18). Prizes: $37k/$18k/$10k main + $10k small-model (E2B/E4B) + $35k paper.

## 2. What actually decides the score (all verified in harness code, not folklore)

1. **Resolution rate**: patch must make the WHOLE target test file pass in Container B (exit 0 + valid JUnit XML + every FAIL_TO_PASS explicitly passed). Empty patch = 0. No abstention credit.
2. **The budget wall is the #1 killer.** Our clean-71 trace audit: **27 of 41 failures (66%) ended at the declared budget wall — 18 of them with a working patch already in the tree**. Failed tasks make their first edit at turn 18 (solved: turn 13) and churn after the patch is in hand (11 of 18 wall cases had a patch and kept spending calls).
3. **Scratch pollution.** 10 of 41 failures committed `repro*.py` files into the graded patch; `fastapi_14873` shipped a patch containing ONLY `reproduce_issue.py` — no source edit at all.
4. **Tool-call parser fragility.** 104-run audit: 60/234 `edit_file` calls and 20/255 `write_file` calls rejected as "mandatory input parameters are not present" (backtick swallows the next argument); 64 of the rejects were exact verbatim resends. Any unhandled exception after `submit_patch` **discards the patch**.
5. **Decode time is the budget.** 31B ≈ 31-39 tok/s single-stream; a 4k-token thought ≈ 2 min. Public trace audits: 76% of a 300 s task budget is pure decode; 8 of 43 steps hold 56% of it (file restatements + prefill spikes); `read_file`'s 150-line cap caused 1,152 duplicated lines across 4 audited runs.
6. **Compaction is lossy**: ADK's `LlmEventSummarizer` keeps only text parts — every tool result vanishes at the 14,336-token threshold (confirmed publicly in thread 754783). Keep root context small; a workflow root breaks compaction entirely.
7. **Anti-tamper**: test files, conftest, pytest.ini, pyproject.toml, setup.cfg, tox.ini, *.pth are reset before grading. pyproject.toml is untouchable → packaging-dependent fixes are unwinnable; do not chase them.
8. **Free tools**: `submit_patch()` and `get_status()` never count against max_tool_calls. The wall-time fallback still grades the working tree on timeout, but never rely on it.
9. **Adapters**: the vLLM LoRA wipe bug was fixed in wheelhouse v23 (now v31, adk_submission 0.2.13); host says "should be fixed" — **canary-test an adapter before building the LoRA plan on it**.
10. **ParallelAgent**: officially unsupported for parallel calls ("We don't support parallel calls", thread 743964) and broken on google-adk 1.36 (issue #7324). LoopAgent can never exit (no `exit_loop` in registry). Keep the root an `LlmAgent`.

## 3. Ranked levers (evidence → expected value)

| # | Lever | Evidence | EV (of 58) | v2 |
|---|---|---|---|---|
| 0 | Zero-score hygiene (alias, 9 tools everywhere, include_thoughts:false explicit, LlmAgent root, timeout≥300, ≤4.5 min) | 16% of teams sit at 0.00 | protects everything | kept |
| 1 | **Budget clock**: poll free `get_status()` every ~6 calls, finalize at ≤7 calls / 150 s left | 27/41 failures at the wall; ceiling up to +18 | +3 to +8 | **NEW** |
| 2 | **Scratch hygiene**: /tmp-only repro + `git status --porcelain` pre-submit | 10/41 polluted patches | +1 to +2 | **NEW** |
| 3 | **Edit-early pacing**: first source edit by call 10; after call 20 no exploration | first-edit turn 18 vs 13 | +1 to +3 | **NEW** |
| 4 | **Parser defenses**: no backticks, never resend verbatim, fallback ladder (shorter old_string → sed -i → write_file) | 60/234 rejected calls | +1 to +2 | **NEW** |
| 5 | **Read economy**: always pass start/end lines; never restate or re-read | 76% decode; 1152 duplicated lines | +0 to +2 | **NEW** |
| 6 | Analyzer AgentTool handoff (read-only, fresh context, ≤200-word report) | ADK semantics verified | 0 to +3 | kept |
| 7 | Sampling T 0.2 / top_p 0.95 / 6,144 output / thinking OFF / **seed 42** | 376-attempt sweep: T0≈T1, 6k sufficient; seed for single-run stability | stabilizer | kept+seed |
| 8 | Skills (`run_skill_script` returns UNTRUNCATED stdout) | our A/B was a paired null (4 vs 3, p=1.0) | 0 | deferred |
| 9 | **LoRA SFT** on rejection-sampled self-trajectories | works only if adapters verified on scorer | +2 to +8 | **v3 track** |
| 10 | Thinking ON for one plan turn | all published Gemma 4 numbers are thinking-mode, but ≈2 min per 4k thought | −3 to +5 | deferred A/B |

Arithmetic: plateau bundle (0.18) + levers 1-7 ≈ **0.24-0.30 public** → medal zone; levers 9 (+10) are what separates 0.30 from 0.40+.

## 4. v2 bundle — what changed and why

Files in `submission_v2/` (all preflight-verified on the current scorer wheels):

| File | Change |
|---|---|
| `prompts/coder_v2.md` | rewritten: 9 hard rules + budget-clock ladder + 6-step workflow with call-count targets + parser defenses + read economy |
| `prompts/analyzer_v2.md` | hard ≤5-call, ≤200-word structured report (FILES / TEST / ROOT CAUSE / CHANGE) |
| `sub_agents/analyzer.yaml` | unchanged handoff shape (include_contents: none, all 9 tools registered) |
| `configs/coder_sampling.yaml` | T 0.2, top_p 0.95, 6,144 output tokens, thinking OFF, **seed 42** |
| `configs/analyzer_sampling.yaml` | T 0.2, top_p 0.95, 2,048 output tokens, thinking OFF |
| `agent.yaml` | root LlmAgent, 9 tools + analyzer agent_tool (`skip_summarization: false`) |
| `eval_config.yaml` | unchanged envelope: 600 s / 60 calls / 4.5 min / 150 turns → worst case 11.2 h < 12 h |

What v2 deliberately does NOT do: no skills (A/B null), no ParallelAgent (unsupported), no thinking (wall-clock), no adapters yet (canary first), no graph-tool prompt guidance (net negative; still registered as crash insurance).

## 5. Verification protocol (gates, not vibes)

- Rerun noise on clean-71 is **4-7 solves** (five nb018 replicates: 23/29/28/30/29). Adopt only **≥ +8 solves AND exact McNemar p < 0.2** vs a same-session, same-concurrency control.
- Local run cost at scorer settings (`concurrency 1`, thinking-off bundle) ≈ 2.5 h per 71 tasks; **max 3 runs per 8 h L4 session, 2 runs per 12 h session**. Never compare against the old concurrency-5 archives.
- CPU-side preflight (`tools/preflight_v2.py`, updated for adk_submission 0.2.13 / swegemma 0.2.11) must pass before anything is submitted — it catches the packaging/config failure class that zeroed 120 teams.
- Public tasks caveat: the public wheelhouse still misses test deps (inline_snapshot, dirty_equals, pytest-httpbin, …) — 52/129 public tasks fail collection in a plain notebook; develop against the sound-117 list and the missing-wheels fix documented in `_upload_l4_batch1`.

## 6. Submission ladder (next 4 slots)

1. **Nov 5 — v2 as-is.** It only adds discipline rules to a validated bundle; risk ≈ 0, upside = the largest verified buckets. Record zip sha256.
2. **Slot 2 — v2.1 (skills)** only if the local gate passes: `skills/locator` (BM25 + git grep wrapper, self-capped output) A/B ≥ +8 on clean-71.
3. **Slot 3 — thinking A/B or best-of-2** decided by the same gate, only if the v2 score lands ≥ 0.20 (else the plateau moved and the wall is elsewhere).
4. **Slots 4+ — v3 LoRA canary → SFT** (§7).
Keep `submission_v1` (0.18-known) as the fallback final pick until v2 beats it on the public LB.

## 7. v3 — LoRA SFT track (the only path beyond ~0.30)

1. **Canary (1 slot + 1 local run)**: submit the sample `main_lora` with lora_B randomized to N(0,1); if the public score moves at all vs the no-adapter control, adapters are live on the scorer.
2. **Data**: rejection-sample self-trajectories of the 31B on the 129 public tasks in the exact 9-tool JSON schema; keep episodes that resolve with ≤28 calls; add hard negatives from our failure taxonomy (malformed call recovery, budget-warning response). Target 1-2k episodes. Community datasets to mine: `moshegolderson/freshswe-py` (post-cutoff unseen-repo SWE tasks, 4.6 GB), `scottweeden/gemma-4-developer-agent-tool-lora-kit`.
3. **Training**: PEFT LoRA r 8-16, text tower only, alpha 2r, target q/k/v/o + gate/up/down; ~110-220 MB per adapter at r16 → 6-8 adapters fit the 3 GiB cap. Train on rented A100/L4 or Kaggle; docs: google/gemma-4-31b-it-qat weights.
4. **Ship**: separate `coder_lora` + `tool_lora` (analyzer); A/B locally before any slot; drop if < +8.

## 8. Paper track ($35k, due Nov 12) — we already own the material

Draft outline: (a) failure taxonomy of a 31B SWE agent from full traces (budget wall / scratch pollution / parser failures / compaction amnesia), (b) the A/B nulls as calibration of harness-level interventions at fixed wall-clock, (c) the free-tools budget-clock protocol as a scaffold contribution. Submit via the paper-track sign-up. Cross-track: paper eligible regardless of final rank.

## 9. Small-model bonus ($10k)

Same bundle compiles for `gemma-4-e4b-it-qat-w4a16-ct` (≈4 GB weights → ~2× decode speed → ~2× more turns in 4.5 min). If v2 lands ≥0.22, spend one slot on the E4B variant and watch the daily small-model tracker (thread 751104). Bonus is fully cross-eligible with the main track.

## 10. Risks

| Risk | Mitigation |
|---|---|
| Queue ~14 h + 1-pending limit eats slots | never have two experiments "ready"; one candidate per slot |
| 12 h overrun still unfixed (host: "Not yet") | keep max_time_minutes ≤ 4.5; preflight hard-fails above |
| Scorer wheel drift (0.2.7 → 0.2.11 changed module paths) | re-run preflight_v2.py against the current wheelhouse after every wheelhouse version bump; diff the wheels |
| Private LB is a single run | prefer stable configs (T 0.2, seed, thinking off); don't chase +1-task variance |
| LoRA still broken on scorer | canary before any SFT investment |
| Public env missing wheels misleading local results | sound-117 list; verify reference patch passes & empty patch fails before trusting a local result |

## 11. Master resource inventory

- Competition: https://www.kaggle.com/competitions/gemma-4-developer-agent (overview has the full harness rules; `HARNESS_README.md` in the Data tab is the definitive spec)
- Starter (inherit Python 3.12 env): `ryanholbrook/getting-started-gemma-4-developer-agent` → Copy & Edit, GPU L4x4, Internet OFF
- Wheelhouse v31: dataset `metric/gemma-4-developer-agent-wheelhouse` (adk_submission 0.2.13, swegemma 0.2.11, google-adk 1.36.1, vllm 0.19.1)
- Our dev set: tasks.jsonl (129 tasks, gold patches), snapshots/, graphs/, embeddings/ in the competition data; sound-117 list in `_upload_l4_batch1/evals`
- Community dev tasks: `moshegolderson/freshswe-py` · LoRA kit: `scottweeden/gemma-4-developer-agent-tool-lora-kit`
- Top public notebooks to study: Budget-Aware Coding Agent V10, SuperAgent, Shape of Doubt; config sanity checkers: `xingling666/same-8-minutes-scores-from-0-05-to-0-20`, `xingling666/a-300-second-budget-is-5-000-output-tokens`
- Competitor public code (Apache 2.0): https://github.com/emamira02/gemma4-swe-agent (S1-S18 bundles + localization study)
- Key threads: 747519 (pipeline/queue, pinned) · 743508 (LoRA fix history) · 743964 (parallel/training-data rulings) · 742807 (distillation allowed if license-compatible) · 754783 (compaction drops tool results) · 755291 (budget anatomy) · 754295 (private-LB single run)
- Frameworks: google-adk 1.36.1 docs, vLLM 0.19.1 (gemma4 tool parser), PEFT/TRL for SFT
- Prior art: Konwinski Prize (9/120 winner on same L4 class), SWE-bench Verified numbers for 30B-class models (~9-10% naive scaffold, 40-54% with long-context scaffolds), SWE-smith / R2E-Gym trajectory-generation methods
