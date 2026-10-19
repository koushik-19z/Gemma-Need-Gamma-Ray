# Kaggle 4x L4 evaluation — environment, runner fixes, batch 1, and the full-split confirmation

Date: 2026-10-18. Work by `xinranju` on the `Gemma-Needs-Gamma-Rays` harness.

## Summary for the team

Three negative results, all measured and reproducible: (1) the 10-id subset had **zero discriminating power** - six
runs resolved the same 8 tasks and failed the same 2; (2) **E1 (contract prompt + 4 tools) is indistinguishable from
the control** on clean 71 (30 vs 30, exact McNemar p = 1.00), and the public "+11" claim does not transfer because its
baseline is ~23 % where ours is already 42 %; (3) E4/E5 never ran, and are near-certain zeros by dominance - their
public effects are smaller than E1's, which measured as zero.

The adoption gate is **lead by >= 8 solves AND p < 0.2**. The p half alone is useless on this split: 2 of 11
same-configuration rerun pairs already reach p < 0.2 on pure noise.

Do not spend more L4 quota on inference-time sampling or prompt knobs. **The next direction is budget-commitment
discipline, not fix quality.** Re-deriving the 41 failures from the archived traces (`train/failure_taxonomy.py`)
corrects an earlier claim in this note: **27 of 41 failures (66 %) end at the declared budget wall** (23 at the 28-call
cap, 8 at the 8-minute wall), and 18 of those already had a patch in the tree. Failures make their first edit at agent
turn 18 against turn 13 for solved tasks, and solved tasks average 19.8 calls against 23.8 for failures. Self-checking
is *not* the problem - 34 of 41 failures did run `pytest` and/or a reproduction. Budget reality: one clean-71 run at the
scorer's `concurrency 1` costs 5.2 h, so a 12 h kernel holds exactly two runs.

## What this change adds

| Path | What |
|---|---|
| `evals/p1_calib.json` | P1 calibration: `nb5` + `nb018` on the same 10 ids, one vLLM, `bench_main` on |
| `evals/exp_e1e4e5.json` | Batch 1: `nb5_ctrl` + three single-variable variants, same 10 ids |
| `submissions/nb5_contract/` | E1: 4 tools (`run_command/read_file/edit_file/submit_patch`) + a "Step 0: extract the contract" prompt |
| `submissions/nb5_t1/` | E4: `temperature 0.2 -> 1.0` |
| `submissions/nb5_tk2k/` | E5: `thinking_budget 4096 -> 2048` |
| `kaggle/eval/notebooks/p1_calib.ipynb` | Self-contained notebook runner for `p1_calib` |
| `kaggle/eval/notebooks/exp_e1e4e5.ipynb` | Self-contained notebook runner for batch 1 |
| `kaggle/eval/run_template.py` | two fixes (below) |
| `build.py` | two fixes (below) |
| `results/l4_p1_calib/` | environment verification (4x L4 / torch `2.10.0` / KV 46,352): `run.log`, `vllm_main.log`, `p1-calib.log`, and the `nb5_l4calib` + `nb018_l4calib` runs |
| `evals/exp_full_confirm.json` | Full-split confirmation: `nb5_ctrl` + E1/E4/E5 on `clean` (71 ids), `concurrency 1` |
| `kaggle/eval/notebooks/full_confirm.ipynb` | Self-contained notebook runner for the full-split confirmation |
| `results/l4_eval_batch1/` | the four `concurrency 1` batch-1 runs (`nb5_ctrl`, `nb5_contract`, `nb5_t1`, `nb5_tk2k`) + `run.log`, `exp-e1e4e5.log` |
| `results/l4_full_confirm/` | the two runs that actually executed (`nb5_ctrl_full`, `nb5_contract_full`) + `run.log` and `kernel_log.jsonl` |
| `notes/l4_final_conclusions.png` | the visual one-page summary of the three results and the corrected gate |
| `train/failure_taxonomy.py` | re-derives the 41 failures from `task_results.jsonl` + `traces/` only; corrects `compare_pair.py`'s narrow `timeout` column |

**How the run dirs are shipped.** Each run appears twice: as `<run>.tgz` (the kernel's own `tar -czf` of the whole run
dir, so `traces/`, `patches/`, `test_outputs/` and `logs/` are all inside), plus `summary.json` and
`task_results.jsonl` expanded next to it for eyeballing. The reason is GitHub's web uploader, which refuses a drop of
more than 100 files: expanded, these eight runs are ~900 files; as tarballs they are eight. `train/compare_pair.py`
and `train/failure_taxonomy.py` both read `traces/`, so **untar a run before running either on it**:

    tar -xzf results/l4_full_confirm/nb5_ctrl_full.tgz -C results/l4_full_confirm/

The local archive this change was prepared in (`_upload_l4_batch1/`) keeps the same runs expanded; only the form differs.

Note on `results/l4_full_confirm/run.log`: Kaggle's output listing is capped at 500 entries and `run.log` sorts after
`results/...`, so it was not in the listing and the file-by-file download could not reach it. `kernel_log.jsonl` is the
verbatim kernel stdout stream fetched from the output API, and `run.log` is that stream decoded to plain text. Every
`RUN_DONE` / `ALL_DONE` / environment line quoted below comes from it.

## Why the environment matters (and how to get it)

The scorer runs on **Kaggle 4x L4 with a Python 3.12 image**. Kaggle's default image moved to
**Python 3.13** (2026-10). On 3.13 the wheelhouse (cp312-only for 9 of its wheels, and no `torch`
wheel at all) fails: `pip install` aborts on the first cp312 wheel, and vLLM's `_C.abi3.so` then
misses a torch C++ symbol. **The 3.12 image is required.**

How to get it, given the CLI cannot set an image:

1. Open the official starter `ryanholbrook/getting-started-gemma-4-developer-agent` and click
   **Copy & Edit**. The copy inherits its `Environment` (the pre-3.13 snapshot -> Python 3.12,
   torch `2.10.0+cu128`). This is verified working: see `results/l4_p1_calib/run.log`.
2. Session options: Accelerator **GPU L4 x4**, Internet **off**.
3. Confirm the **31B** model (`gemma-4-31b-it-qat-w4a16-ct`) is attached.
4. Paste the code cell from `kaggle/eval/notebooks/*.ipynb`, then **Save Version -> Save & Run All**.

CLI limitation: `kernel_push_request` has **no** `dockerImage` and **no** `machineShape` field
(only `dockerImagePinningType`, values `original`/`latest`). `kaggle kernels push` therefore sends
`original`, pinning the kernel to the image it was *created* with (today = 3.13) and **overriding**
a UI environment choice. Do not push; use the UI.

## Two traps found while booting on Kaggle

1. **Copying the official starter drags in its 12B model mount.** `run_template` picks a model with
   `sorted(model_cfg)[0]`, and `.../gemma-4-12b-...` sorts before `.../gemma-4-31b-...`, so vLLM
   loaded the 12B and died in the multimodal path:
   `ValueError: Expected hidden_size to be 3840, but found: 256`. Fixed: prefer a `31b` path.
   (The official notebook survives this only because it passes `--hf-overrides` for the 12B; our
   bundles declare the 31B and need no override.)
2. **`asyncio.run()` inside a notebook.** The runner was written for a *script* kernel; in
   ipykernel there is already a running loop ->
   `RuntimeError: asyncio.run() cannot be called from a running event loop`, and every run fails
   after the ~8-minute setup. Fixed with a `run_sync()` that offloads to a thread, the same trick
   the official starter notebook uses.

## Measured on the real hardware (kernel `p1-calib`, 2026-10-18)

| Metric | Kaggle 4x L4 | rented box (repo) |
|---|---|---|
| GPU / torch / Python | 4x NVIDIA L4 / 2.10.0+cu128 / 3.12 | same |
| vLLM boot | 350 s | 266-354 s |
| KV cache, no adapter | **46,352 tokens** | 46,352 |
| max concurrency @32k | 8.74x | 8.74x |
| decode | 31.4-39.5 tok/s | 38.9-40.0 |
| prefill 20k | 15.1 s | 15.0 s |

So the rented box and Kaggle L4 are **1:1 comparable**; box timings and budget projections carry over.

## Runner fixes in this change

- `kaggle/eval/run_template.py`
  - `run_sync()`: notebook-safe event loop handling (script kernels keep the fast path).
  - prefer a `31b` model path so an extra 12B mount cannot hijack the server.
- `build.py`
  - `machine_shape` default `NvidiaL4` -> **`l4x4`** (`NvidiaL4` resolves to 2x Tesla T4 on this CLI
    and `run_template`'s GPU guard then aborts to save quota).
  - push uses the `kaggle` executable when present, and retries without `--accelerator` on older
    CLIs that reject the flag.

## Batch 1 design

All runs use the **same 10 ids** (`fastapi_14786, fastapi_14372, fastapi_14301, rich_2943,
rich_3882, rich_3905, fastapi_14794, rich_3043, rich_3930, fastapi_15800`) and the same budget
(240 s / 28 calls / 8 min / 80 turns), one vLLM, `concurrency 1`, so every variant is paired
against `nb5`.

| run | vs nb5 | rationale |
|---|---|---|
| `nb5_ctrl` | control | re-run of nb5 to size the rerun noise floor |
| `nb5_contract` | +4 tools, contract prompt | public claim: dev 27/70 vs baseline 16/70 |
| `nb5_t1` | temperature 1.0 | public forum: temp 1.0 ties the best (51/129) |
| `nb5_tk2k` | thinking_budget 2048 | public forum: 2048 -> 50/129 vs 4096 -> 48/129 |

## Batch 1 result: the 10-id subset could not discriminate (zero flips)

Both kernels completed on the real shape, and the environment was re-verified a second time on the 4x L4: torch
2.10.0+cu128, KV cache 46,352 tokens, decode 31.3-39.6 tok/s, 20k prefill in 15.1 s.

| run | resolved | failed | calls / wall on those two |
|---|---|---|---|
| `nb5_l4calib` (p1) | 8/10 | `rich_3930`, `fastapi_15800` | 27 / 442 s, 11 / 487 s |
| `nb018_l4calib` (p1) | 8/10 | same two | 22 / 458 s, 28 / 205 s |
| `nb5_ctrl` | 8/10 | same two | 28 / 433 s, 28 / 278 s |
| `nb5_contract` (E1) | 8/10 | same two | 17 / 424 s, 23 / 249 s |
| `nb5_t1` (E4) | 8/10 | same two | 28 / 315 s, 28 / 298 s |
| `nb5_tk2k` (E5) | 8/10 | same two | 24 / 483 s, 28 / 290 s |

**All six runs resolved exactly the same 8 ids and failed exactly the same 2.** `compare_pair.py` reports an empty
"solved only by" list on both sides for ctrl vs E1, ctrl vs E4, ctrl vs E5 and nb5 vs nb018 - **zero flips in every
pairing**. The subset therefore has no discriminating power at all, not even at the noise level, so it cannot rank the
variants either. The batch answered its smoke question (no crash, no regression, environment 1:1) and produced no A/B
signal. All four bundles share the same budget (`240 s / 28 calls / 8 min / 80 turns`, printed per-run in the kernel's
own `run.log`), so budget was not a confound between them.

**Both failures are budget walls, not reasoning failures.** `fastapi_15800` hits the `max_tool_calls: 28` cap in 5 of
the 6 runs (the sixth stops at 11 calls / 487 s, i.e. the 8-minute wall); `rich_3930` burns 22-28 calls and 315-483 s.
A sampling knob cannot change an outcome that is decided by exhausting the call/time budget, which is why E4/E5 are
**structurally** unable to move these two tasks. This bounds the useful variant space: these tasks need budget
headroom, not different sampling.

**The one usable signal: E1 buys headroom.** At identical outcomes, `nb5_contract` cut median tokens per task from
232,945 to 149,857 (-36 %) and calls per task from 22.8 to 18.0, while E4/E5 did not (187,950 / 182,817 tokens; 21.1 /
19.8 calls). That is the only mechanism in the batch that points at the observed failure mode, which makes E1 - not
E4/E5 - the candidate worth spending a full split on. It is evidence of an efficiency change, not of a score gain.

**Cost at the scorer's setting (`concurrency 1`), measured on this shape.** A 10-task run costs 29-33 min (~3 min per
task). The archived clean-71 L4 baselines cost 132-147 min: `v2_clean` 16/71 in 132 min, `v3_clean` 22/71 in 147 min,
`v3_wh012` 20/71 in 134 min, `v4_think` 24/71 in 297 min (thinking on). Add ~6-10 min of vLLM boot. So a normal
clean-71 run is about 2.5 h, and a four-run session does not fit an 8 h budget - **at most three runs per session**
(one control plus two variants).

**The existing clean-71 controls cannot be reused (concurrency confound).** Every archived clean-71 baseline in
`evals/box_*.json` ran at `concurrency 5` (or 4), and `concurrency` is passed straight into `Evaluator(...)`. Only the
L4 runs use `concurrency 1`, which is the scorer's setting. Running a candidate at 1 and comparing it against a
control at 5 would confound the variant with GPU contention (contention -> longer wall clock -> more timeouts) - the
exact failure channel we are trying to measure. A full-split confirmation therefore needs **its own control, in the
same session, at the same concurrency**.

Reproduce the zero flips (on the batch-1 run dirs of the two L4 kernels, one pair at a time):

    py train/compare_pair.py <nb5_ctrl run dir> <nb5_contract run dir>     # and ctrl vs nb5_t1, ctrl vs nb5_tk2k

## Full-split confirmation (clean 71, `concurrency 1`): E1 is the control

Kernel `xinranju/full-confirm`, started 2026-10-18 11:42 UTC. Same shape again: 4x L4, torch `2.10.0+cu128`, vLLM up
in 349 s.

```
16:59:01 RUN_DONE nb5_ctrl_full     : resolved 30/71 in 309 min
22:22:14 RUN_DONE nb5_contract_full : resolved 30/71 in 323 min
22:22:23 ALL_DONE after 10.67 h
```

Only two of the four queued runs executed. **A clean-71 run at `concurrency 1` costs about 5.2 h**, not the 2.5 h that
`v2_clean` (132 min) suggested - this bundle carries thinking (`nb5` = `thinking_budget: 4096`), like `v4_think`
(297 min). At ~5.2 h per run a 12 h kernel holds exactly two runs, so E4 (`nb5_t1`) and E5 (`nb5_tk2k`) never started.

Paired result (`train/compare_pair.py`, 71 tasks in common):

| run | solved | empty patch | timeout | calls/task | median tok/task | 2+ compactions |
|---|---|---|---|---|---|---|
| `nb5_ctrl_full` | 30 | 9 | 6 | 22.1 | 236,324 | 8 |
| `nb5_contract_full` (E1) | 30 | 12 | 5 | 22.1 | 234,008 | 14 |

    solved only by nb5_ctrl_full:     3 - fastapi_5077, fastapi_9425, rich_3480
    solved only by nb5_contract_full: 3 - fastapi_14616, fastapi_9753, rich_3506
    exact McNemar p = 1.00

**Verdict: E1 is indistinguishable from the control.** Net 0 solves, p = 1.00, and the 3-3 flip sits well inside the
4-7 solve rerun band measured earlier (that band is from the box at `concurrency 5`; the single concurrency-1 control
here, 30, is consistent with the box `nb5` replicates 27/30/31). E1 fails the corrected gate (`>= 8` ahead AND
`p < 0.2`) by the widest possible margin. It also came out mildly worse on both proxy metrics - more empty patches
(9 -> 12) and more 2+-compaction tasks (8 -> 14) at identical solves.

**A prediction of mine that did not survive.** On the 10-id subset E1 cut median tokens/task by 36 % (232,945 ->
149,857) and calls/task from 22.8 to 18.0, and I inferred from that it "buys budget headroom" and was therefore the
mechanism-backed candidate. On the full split it evaporates: 236,324 -> 234,008 tokens, 22.1 -> 22.1 calls. The subset
delta was a property of those 10 ids, not of the variant. **Treat the subset's token/call deltas as non-evidence**, the
same way the subset's solve counts are non-evidence.

**Why the public claim does not transfer.** The public figure is +11 (dev 27/70 with the contract tools vs a 16/70
baseline). Our control is already at 30/71 (42 %) where that baseline is ~23 %, so the claimed gain is measured against
a much weaker agent. A prompt that lifts a weak baseline can easily do nothing on top of `nb5` - which is what we see.
Do not cite that claim as support for a `nb5`-based submission.

**Failure decomposition on clean 71 (control).** 30 solved / 41 failed. The initial reading of this - "9 empty patch,
6 timeout, 26 wrong fix, so wrong-fix is the largest addressable bucket" - was **wrong**, and the mistake came from
`train/compare_pair.py`: its `timeout` column only counts tasks whose `error` string contains "timeout", which misses
every task that simply ran to the `max_tool_calls: 28` cap. Re-deriving the taxonomy from the trace tool calls gives
**27 of 41 failures (66 %) ending at the declared budget wall**, which is the correct largest bucket. See the next
section.

## Failure root-cause analysis, from the archived traces (no GPU)

`train/failure_taxonomy.py` reads only `task_results.jsonl` and `traces/`, for both full-split runs. "At the wall" means
`tool_calls >= 28` (the declared cap) or `duration_seconds >= 470` (the declared cap is 480 s, so 470 leaves a margin).
Agent turns come from the trace's `source == "agent"` steps; an edit is any `edit_file` call plus any `run_command` that
writes a `.py` file or uses `sed -i`.

| bucket | `nb5_ctrl_full` | `nb5_contract_full` |
|---|---|---|
| resolved | 30 | 30 |
| **at the wall, with a patch already in the tree** | **18** | 15 |
| **at the wall, nothing shipped** | **9** | 12 |
| self-checked, tests still failed | 11 | 12 |
| shipped, never self-checked | 2 | 1 |
| patch broke test collection (`test_exit_code == 2`) | 1 | 2 |

The split is stable across the two runs, and **27 of 41 failures end at the budget wall in both**.

Budget actually consumed:

| group | mean calls | median calls | max | at the 28-call cap |
|---|---|---|---|---|
| resolved (n=30) | 19.8 | 21 | 28 | 6 |
| failed (n=41) | 23.8 | 28 | 28 | 23 |

Edit timing, in agent turns:

| group | median turns | median first edit | median last edit | median edits |
|---|---|---|---|---|
| resolved | 24 | turn 13 | turn 14 | 2 |
| failed | 31 | turn 18 | turn 25 | 2 |

So failed tasks start editing five turns later and then keep going for seven more turns. Inside the 18 wall-with-a-patch
cases, **11 had their last edit four or more turns before the end** (one task made 11 edits) - they were still churning
with a patch already in hand when the budget ran out. The bundle's prompt already says "have a source edit in place by
call 10" and "after call 20, do not explore: finish, verify once, submit", and 27 failures still ran to the cap. The
instruction is stated, not enforced, and nothing in the loop tells the agent how much budget is left.

**A separate, cheap defect: the agent's own scratch files get graded.** 10 of the 41 failures committed reproduction
scripts into the patch - `repro.py`, `reproduce_issue.py`, `repro_async.py`, `repro_partial.py`,
`repro_partial_wrapped.py`, `repro_2.py` .. `repro_4.py`, `repro_words.py`, `repro_broken_pipe.py`,
`reproduce_broken_pipe.py`. Two of the four collection-broken tasks are among them, and `fastapi_14873`'s patch
contains **only** `reproduce_issue.py` - no source edit at all. The harness grades the working tree as it stands, so
anything left behind is graded.

**Levers this rules out.** Self-checking: 34 of the 41 failures did run `pytest` and/or a reproduction (19 reproduction
only, 11 both, 4 pytest only); only 2 checked nothing at all, so "verify your fix" pushes on an open door. Sampling
knobs: untouched by anything above.

**Ranked direction.** (1) Make the remaining budget visible to the agent - for example append
`[tool call 12 of 28, 3:20 left]` to each tool result - and cut the post-patch churn, since 11 of the 18 wall cases had
a patch in hand and kept spending calls; ceiling up to +18. (2) Keep scratch files out of the graded diff (work under
`/tmp`, or clean up before finishing); 10 failures are polluted, one of them fatally. Both are enforceable in the
bundle/harness rather than being new prompt strategy, and both still need a `concurrency 1` clean-71 pairing against a
fresh control to clear the `>= 8` gate.

Reproduce every table above (defaults to the run dirs shipped with this change):

    py train/failure_taxonomy.py
    py train/failure_taxonomy.py results/l4_full_confirm/nb5_ctrl_full results/l4_full_confirm/nb5_contract_full

## Measured rerun noise floor, and the corrected adoption rule

The batch was originally designed to adopt a variant when `compare_pair.py` reported **McNemar p < 0.2 AND >= 3
tasks ahead**. Both halves of that gate are wrong, and this section is the evidence. Measure the noise floor
first, then gate on it.

`train/compare_pair.py` was first validated against **same-configuration replicate pairs already in
`results/box/`**, not against a candidate: `nb018_r1..r6` are all `bundle: nb018` on the `clean` split
(`evals/box_b2..b5.json`), and `nb5_a/b/f` are the same bundle `nb5`. Exact McNemar, two-sided, 71-task pairs
unless noted:

| pair | only A | only B | discordant | p |
|---|---|---|---|---|
| nb018_r1 vs r2 | 1 | 7 | 8 | 0.07 |
| nb018_r1 vs r3 | 0 | 5 | 5 | 0.06 |
| nb018_r3 vs r5 | 4 | 6 | 10 | 0.75 |
| nb018_r2 vs r5 | 4 | 5 | 9 | 1.00 |
| nb018_r2 vs r6 | 4 | 4 | 8 | 1.00 |
| nb5_a vs b | 3 | 2 | 5 | 1.00 |
| nb5_a vs f | 6 | 2 | 8 | 0.29 |
| nb5_b vs f | 3 | 0 | 3 | 0.25 |
| nb018_r4 vs r6 | 2 | 1 | 3 | 1.00 (34 common) |
| nb018_r1 vs r4 | 1 | 1 | 2 | 1.00 (34 common) |
| nb018_r4 vs r5 | 1 | 3 | 4 | 0.62 (34 common) |

Same configuration, five full 71-task reruns of `nb018`: **23 / 29 / 28 / 30 / 29** solved (spread 7); three of
`nb5`: **27 / 30 / 31** (spread 4). So on 71 tasks the rerun noise floor is **4-7 solves (5.6-9.9 %)**, the flip
rate is a median 8 of 71 discordant (~11 %; the docstring's "~15 %" is mildly high), and **2 of 11 replicate
pairs (18 %) already give p < 0.2 on pure noise**.

Corrected rule, and what it means for this batch:

- **`p < 0.2` is not a valid "indistinguishable" gate** - identical runs reach p = 0.06, so the hint
  `compare_pair.py` prints (`p > 0.2 means indistinguishable from rerun noise`) is uncalibrated for this split.
  A low p is necessary but not sufficient; keep it as reported evidence, never as the sole gate. (The tool itself
  is left untouched - it belongs to the shared harness, this note is the correction.)
- **On 71 tasks**, adopt only if the candidate leads the control by **>= 8 solves** (beyond the largest observed
  same-config spread of 7) *and* p < 0.2. Below that it is inside rerun noise.
- **On this 10-id batch, no variant can be adopted.** Exact McNemar needs the winner to take ~80 % of the
  discordant tasks to pass p < 0.2 (10 discordant -> at most 2 losses gives p = 0.11; 7 discordant -> at most 1
  loss gives p = 0.125; 8-2 is already 0.11, 7-3 is 0.34), while the noise floor predicts ~1 flip on 10 tasks.
  These runs may only (a) catch a crash or a large regression, and (b) rank which single variable deserves a
  full-split confirmation run. E1/E4/E5 can only be adopted after a `devB` / full `clean` rerun.

Reproduce:

    py train/compare_pair.py results/box/nb018_r1 results/box/nb018_r2     # and the other pairs above
    py -c "import json,sys; rows=[json.loads(l) for l in open(sys.argv[1])]; print(sum(r['resolved'] for r in rows))" results/box/nb018_r1/task_results.jsonl
