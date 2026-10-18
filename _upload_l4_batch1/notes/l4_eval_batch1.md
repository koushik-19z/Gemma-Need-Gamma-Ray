# Kaggle 4x L4 evaluation — environment, runner fixes, and batch 1

Date: 2026-10-18. Work by `xinranju` on the `Gemma-Needs-Gamma-Rays` harness.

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
| `results/l4_p1_calib/` | raw `run.log` + `vllm_main.log` from the first successful 4x L4 boot |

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

Decision rule: adopt only if `compare_pair.py` gives **McNemar p < 0.2 AND >= 3 tasks ahead**.
