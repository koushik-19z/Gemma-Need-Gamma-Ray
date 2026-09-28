# Gemma 4 Developer Agent Competition — full analysis and the path to 0.50

Date: 2026-09-28. Account: `gwey1025` (token supplied in chat). Competition: `gemma-4-developer-agent`, deadline 2026-12-02, 1 submission/day, 2 final picks, $65k (37/18/10k). Paper track separate ($35k, 2026-11-12).

Sources: competition pages, 29 discussion threads (host answers), HARNESS_README, the actual harness wheels (swegemma 0.2.7 / adk_submission 0.2.11 / adk_eval_core 0.1.0) and the pinned google-adk 1.36.1 read line by line, 24 public notebooks, 6 web-research sweeps, 2 multi-agent workflows with adversarial verification (notes/*.md hold the raw outputs).

---

## 1. What the competition actually is

| Item | Fact | Source |
|---|---|---|
| Task | SWE-bench-style: agent gets an issue + repo at base_commit, must leave a patch; hidden tests (test_patch) run in a fresh container; resolved iff pytest exit 0 on the whole target test files AND every added `test_*` passes (no skips). | verification.py |
| Metric | resolved / total. No abstention credit. Empty patch = 0. | metric |
| Hidden set | ~120 tasks from PRIVATE, unseen repos, split ~58 public / ~60 private, curated so a frontier model passes or is within one test. Hidden tasks were reviewed far more strictly than the 129 public ones. | Data page, host 743817 |
| Public LB | exactly 58 tasks (floor(k/58) reproduces the 0.01/0.03/.../0.15 lattice). Top = 9/58 = 0.15 (Makus, alexmartinez75). 13 teams at 8/58, ~62 at 7/58, 120 teams at 0.00. **0.50 = 29/58.** | 743506, LB CSV |
| Model | only `gemma-4-31b-it-qat-w4a16-ct`, vLLM on 4x L4 (TP=4), max_model_len 32768, LoRA slots exist but adapters are a silent no-op today (vLLM registers Gemma4 decoder layers twice, reset_lora wipes them; host: "will address"). Official sample WITH adapters fails outright. | 743508, 743213 |
| Submission | zip with declarative ADK YAML only (agent.yaml, prompts, sub_agents, configs, skills/*.py, adapters/*.safetensors). No Python entrypoints. Callbacks in YAML are accepted but INERT. | adk_submission source |
| Compute cap | ~120 tasks run SEQUENTIALLY inside one 12h Kaggle run; overrun currently errors the whole submission (fix "planned"); Phase-2 validation (~2h) is outside the cap; vLLM startup ~9-13 min; per-task container setup ~1 min. => ~5 min/task agent time is the hard envelope. | host 743063/743663, kernels |
| eval_config.yaml | scorer reads ONLY timeout_seconds, max_tool_calls, max_time_minutes, max_turns (default = no limit). `timeout_seconds` is also the Phase-2 pytest timeout (the sample's 60s can zero a correct patch). | host, verification.py:502 |

## 2. Training data (129 public tasks) — what the fixes look like

- fastapi 67, rich 48, requests 13, httpx 1. No hints. Gold fixes: median 8 added lines, 71% one file, 0 new files, 10% >100 lines (feature PRs). Problem statements are mostly PR titles/bodies; only **19% name a gold file** and only 11% contain a traceback → **localization is the bottleneck**, not code writing.
- 12 public tasks are undecidable in the scoring container (8 requests tasks: py3.13 SSL strict + pytest-httpbin cert; fastapi_14186/15745, rich_3486 version-gated skips; rich_3472 qualname drift). Exclude them from any local metric (sound set = 117).
- Local scores on public tasks overestimate hidden by 4-5x (busyaprime 28% local → 6.9% LB; prvsiyan 44% → 8.6%): Gemma has memorized fastapi/rich/requests, the hidden repos are unseen.
- Provided "code intelligence" is net negative: graphs contain only `calls` edges and **zero async functions**; embeddings are near-collapsed (random-pair cosine 0.78-0.90); `search_similar_code` is a node-NAME lookup (no NL query) that returns whole-class source **with no length cap** (100k-260k chars → instant context overflow → patch lost). Plain grep on issue identifiers finds the gold file 67/129 vs 35/129 for the embeddings.

## 3. Harness mechanics that decide scores (verified in code, not the README)

1. **Time.** Per-task clock starts after container setup (`start_agent_session`), `asyncio.timeout(max_time_minutes*60)` wraps the loop, a timed-out task still gets its working tree graded (fallback `git add -N . && git diff`). Decode ≈34 tok/s single-stream; prompt ≈9k tokens/turn (p90 14k); thinking-off tool turn ≈3-6 s; one 4k-token thought ≈2 min.
2. **Thinking.** `thinking_budget` is NEVER forwarded to vLLM; only its sign toggles `enable_thinking`. Organizer defaults merge `thinking_budget: 4096` under your config, so thinking is ON unless `include_thoughts: false` is set on EVERY agent. `thinking_budget: 0` is a schema error (ge=1). With thinking on, reasoning is bounded only by `max_output_tokens`.
3. **Context.** vLLM rejects prompt + max_output_tokens > 32768 with a 400 that is NOT retried. Token-threshold compaction (14336, keep last 5 events) runs before every LLM call in ADK 1.36.1, but its summary keeps only text parts: every tool result vanishes. AgentTool children get no compaction (fresh Runner).
4. **Patch-losing crash path.** Only `TimeoutError`/`LlmCallsLimitExceededError` are caught inside the loop. Any other exception — bare `{var}` in an instruction (KeyError), a hallucinated/unregistered tool name (ValueError in functions.py:1003, no harness callback catches it), malformed tool-arg JSON (unguarded json.loads), vLLM 400, compaction when the ROOT is a Sequential/Parallel/Loop agent — reaches `except Exception` with `agent_patch=''`. **The task scores 0 even if submit_patch already succeeded.**
5. **submit_patch semantics.** Free; snapshot of the tree; only the LAST call counts; after it, the next text-only reply ends the session. So: never "checkpoint" early; submit once, last, then one sentence. If never called, the tree is graded anyway on any exit.
6. **Anti-tamper.** Test files, conftest, pytest.ini, pyproject.toml, setup.cfg, tox.ini, *.pth are reset/deleted before grading; edits to them can make test_patch fail to apply (= 0). pyproject.toml is reset too, so fixes that need packaging changes are unwinnable.
7. **Tools.** 7 counted (run_command, read_file, write_file, edit_file, 3 graph tools), 2 free (submit_patch, get_status); a failed call still costs a unit; run_command stdout/stderr are HEAD-truncated at 5000 chars with no marker and any non-zero exit (grep no-match) returns `CommandError`; read_file ≤150 lines/10k chars, no line numbers; edit_file 3-tier fuzzy match, unique anchor required.
8. **Skills.** `skills: [skills/<kebab-name>]` → SkillToolset (list_skills/load_skill/load_skill_resource/run_skill_script); scripts must be `.py` (`.sh` extension is rejected by the extension whitelist), run inside the sandbox as `/workspace/.adk_exec_*.py`, cost ONE tool call, and return stdout UNTRUNCATED (must self-cap). The toolset injects its own "you MUST call load_skill first" system text on every call. Never list `run_skill_script` under `tools:` (crash).
9. **Workflow agents.** LoopAgent cannot exit (no exit_loop tool, callbacks inert) → runs max_iterations. ParallelAgent branches share one /workspace and one tool lock (parallel edits collide; parallel read-only work is fine; LLM calls do overlap). A workflow ROOT breaks compaction (ValueError) and every nudge re-runs the whole pipeline. **Keep the root an LlmAgent.**
10. **AgentTool.** Fresh session seeded with parent state (`{problem_description}` works inside), plugins propagate (child LLM calls count toward max_turns), child tool calls count toward max_tool_calls, only the final text returns to the parent. `skip_summarization: true` ends the parent's invocation right after the tool returns (costs a nudge round-trip) — use `false`.

## 4. Why the field is stuck at 0.10-0.15

Every scoring bundle is the same thing: one ReAct coder (+ optional read-only analyzer AgentTool), thinking off, T 0.2, ≤8k output, no eval_config, first patch shipped. Black Cat's lab (10 prompt variants × 19 tasks on the real 4xL4) differs by 0-1 task: **prompt polish is saturated**. Measured loss classes on the real stack: 45% of patches are empty (busyaprime, 645 patches); 62% of runs make zero successful edits although the gold file was opened by turn 3; verbatim repeat loops at T 0.2 (13/19 runs); 1-2 of 16 tasks per run die of context overflow (patch discarded); 120/746 teams at 0.00 from packaging/config errors (snake_case skill names, `{hints}` KeyError, wrong alias, adapters dir, 12-min caps overrunning 12h).

Published calibration for this regime: 30B-class models at 32k context with no context management score ~9-10% on SWE-bench; the same models reach 40-54% with long context + mature scaffolds; Gemma 4 31B third-party SWE-bench Verified ≈52-54% (thinking mode, bf16, unlimited scaffold). Konwinski Prize (2025, same L4x4 class, Qwen2.5-Coder-32B): teams that attempted everything resolved ~10-11%. So 0.15 is the expected output of the current recipe, and the gap to 0.50 is scaffold + wall-clock engineering, not model IQ — but the adversarial verifiers were blunt: no single lever is worth more than ~+2 tasks, and several "obvious" levers are already priced into the 0.12 bundles.

## 5. Levers, ranked by verified expected value (58-task public denominator)

| # | Lever | Expected | Status of evidence |
|---|---|---|---|
| 0 | **Zero-score hygiene** (preflight: alias, extensions, no `{var}` except `{problem_description}`/`{hints?}`, all 9 tools registered on every agent, include_thoughts:false everywhere, root = LlmAgent, timeout_seconds ≥300, max_time_minutes ≤5) | protects everything; 16% of teams are at 0.00 | verified in code |
| 1 | **Budget envelope from measured throughput**: max_time_minutes 4.5 (raise to 6-7 only after the host ships "unfinished=0"), timeout_seconds 600, max_tool_calls 60, max_turns 150, thinking off, max_output_tokens ~6k root / 2k analyzer | 0 to +1 vs the uncapped 0.12 runs; removes the whole-run-error tail | host answers + code |
| 2 | **Identifier-first localization + Phase-2-faithful verification recipe** (grep with NO-MATCHES wrapper, narrow reads, repro in /tmp, ONE targeted whole test file `> /tmp/t.log; tail -40`, submit once last) | 0 to +2 | partially priced in |
| 3 | **Fresh-context handoff**: read-only analyzer AgentTool (include_contents none, hard ≤200-word report, tool calls capped) so the coder never pays for exploration | 0 to +3 | ADK semantics verified; effect unmeasured |
| 4 | **Skill toolkit** (`locate.py` = BM25 + git grep over non-test .py from identifiers passed as args; `verify.py` = py_compile + diff lint + targeted pytest tail; self-capped 3k chars) | 0 to +2, negative tail if the injected skill instructions cost turns | mechanics verified; ship only after a local run shows the model calls it |
| 5 | **Sequential best-of-2 with execution selection** (repro + targeted test decide; revert with `git checkout -- <file>`; only if get_status shows ≥2 min left) | 0 to +3 | Konwinski/R2E-Gym evidence; wall-clock is the risk |
| 6 | **Thinking ON for one plan/fix turn with max_output_tokens 4-6k** (all Gemma 4 published numbers are thinking-mode; community reports loops with thinking on) | −3 to +5, highest variance | must be A/B'd |
| 7 | **ParallelAgent read-only localizers** (decode is bandwidth-bound: batch 2-3 costs ~1.2x wall-clock; KV fits 3-4×12k contexts) | +1 to +2 | vLLM gemma4 parser races under concurrency (#50889) — test for empty tool_calls |
| 8 | **LoRA SFT on rejection-sampled self-trajectories in the exact 9-tool format** (r 8-16, text tower only, from `gemma-4-31b-it-qat-q4_0-unquantized`) | +2 to +8 when adapters work; **0 today** | blocked by the scorer bug; canary adapter first |

Honest arithmetic: hygiene + envelope + recipe + handoff + skills ≈ 0.20-0.30; adding execution-verified candidates that fit the clock ≈ 0.30-0.40; **0.50 requires either (a) thinking-mode gains that fit the clock, (b) working adapters trained on trajectories, or (c) both.** Nobody public has any of (5)-(8).

## 6. Recommended configuration for the first submission (v1, "safe-A+")

```
agent.yaml            root LlmAgent coder: all 9 tools + agent_tool analyzer (skip_summarization: false)
sub_agents/analyzer.yaml  read-only LlmAgent, include_contents: none, all 9 tools registered, prompt-restricted to run_command/read_file
configs/coder_sampling.yaml     temperature 0.3, top_p 0.95, max_output_tokens 6144, include_thoughts: false
configs/analyzer_sampling.yaml  temperature 0.2, top_p 0.95, max_output_tokens 2048, include_thoughts: false
eval_config.yaml      timeout_seconds 600, max_tool_calls 60, max_time_minutes 4.5, max_turns 150
```
Rationale: identical to the 0.12-0.13 consensus except (i) an explicit failsafe envelope that cannot overrun 12h even if every task hits the cap (120 × 5.5 min + 13 min ≈ 11.2h), (ii) Phase-2 timeout that cannot zero a correct patch, (iii) all crash paths closed, (iv) smaller max_output_tokens to buy prompt room. Bundle at `E:\Claude code\gemma4\submission_v1\`; preflight at `E:\Claude code\gemma4\tools\preflight.py` (compiles with the pinned wheels offline).

## 7. Plan (two months, one LB slot per day)

**Week 1 — instrument, bank a score, measure.**
1. Day 1 (CPU): preflight v1; submit it (bank a score, validate the pipeline end to end). Build the sound-117 list and a 32-task stratified dev subset; write the trace failure-taxonomy parser (overflow / loop / edit-fail / empty / test-edit / no-submit / timeout / verify-fail).
2. Day 2-3 (Kaggle L4x4, wheelhouse vLLM): measure what nobody has published — single-stream tok/s and prefill at 4k/14k/28k, per-turn latency thinking on/off, batch-2/3 scaling. Run the 0.12 baseline and v1 on the 32-task subset with the exact scorer config; derive the per-task budget from data, not guesses.
3. Day 4-5 (CPU): `locate.py`/`verify.py` skills, unit-tested with `python -B` against the 129 snapshots (Hit@1/5/10 target ≥35/55/65%); unseen-repo dev set (16-24 SWE-rebench/SWE-smith-style tasks in post-2025 low-star pure-Python repos) rendered as tasks.jsonl + snapshots, gold verified in the local grader.

**Week 2 — one variable per slot.** v2 = handoff + skills + recipe; A/B thinking-on-for-plan vs off; T 0.3 vs 0.7 on the fixer; sequential best-of-2 gated by remaining time. Ship a variant only if it beats the previous by ≥3 tasks on ≥50 local tasks and the wall-clock projection (120 × (mean + setup) + boot) stays under 10.5h.

**Weeks 3-6 — the multiplier.** Archive every resolved local trajectory in the harness tool format. When the host confirms the LoRA fix (thread 743508) and a rank-8 canary adapter demonstrably changes outputs on the wheelhouse vLLM locally, train r 8-16 text-tower adapters on rejection-sampled self-trajectories (+ SWE-smith-style synthetic bugs in OTHER repos), separate adapters per role if useful, and A/B on the real stack before spending a slot. Ask the hosts now: ParallelAgent concurrency limits on the scorer, and whether self-generated / open-model-distilled trajectories are allowed (742807 unresolved).

**Always:** log every submission with zip sha256 + local prediction; treat LB deltas <2 tasks as noise; never rerun the 60-min default without a cap; never touch tests/config files; never submit a bundle the preflight has not compiled.

## 8. Open questions to watch on the forum
- 12h overrun → "unfinished tasks = 0" fix (743964/743063). Until then max_time_minutes ≤5.
- LoRA wipe fix and adapter loading ETA (743508). Adapters are dead until then.
- Distillation from proprietary/open models for training data (742807, "conferring").
- ParallelAgent concurrency cap on the scorer (743964).
- Scorer compaction config and Docker vs subprocess backend (743752).

## 9. Files
- `notes/harness_audit_synthesis.md`, `notes/harness_audit_mechanics.md` — code-level mechanics with file:line citations + verifier votes.
- `notes/adk_1_36_internals.md` — ADK runtime semantics (Parallel/Loop/Sequential/AgentTool/skills/compaction).
- `notes/strategy_synthesis_wf1.md` — the research workflow's diagnosis, 12 levers, 24 adversarial verdicts.
- `notes/web_research.md` — 6 sourced research sweeps (model, scaffolds, LoRA, throughput, Konwinski prior art, grading).
- `notes/public_notebooks_summary.md` — all 24 public notebooks, structured.
- `data/task_index.csv`, `data/task_features.json` — per-task features of the 129 training tasks.
