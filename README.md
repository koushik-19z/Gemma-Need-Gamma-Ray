# Gemma 4 Developer Agent — competition workspace

Kaggle: **Google - The Gemma 4 Developer Agent Competition** (`gemma-4-developer-agent`, deadline 2026-12-02).
Post-train / scaffold `gemma-4-31b-it-qat-w4a16-ct` into an autonomous SWE agent evaluated SWE-bench-style on ~120 hidden tasks from private repos.

## Layout

| Path | What |
|---|---|
| `kaggle_notebook/gemma4-swe-agent-v1.ipynb` | Self-contained Kaggle notebook: writes the declarative ADK bundle and zips it to `/kaggle/working/submission.zip` (agent.yaml at root). CPU only. |
| `submission_v1/` | The bundle sources: `agent.yaml` (root coder), `sub_agents/analyzer.yaml` (read-only locator AgentTool), `prompts/*.md`, `configs/*.yaml`, `eval_config.yaml`. |
| `tools/preflight.py` | Offline validator: compiles the bundle with the pinned scorer wheels (google-adk 1.36.1, adk_submission 0.2.11, swegemma 0.2.7), checks model alias, thinking flag, tool names, `{placeholder}` safety, eval_config sanity, and builds the zip. |
| `tools/make_notebook.py` | Regenerates the Kaggle notebook from `submission_v1/`. |
| `notes/STRATEGY.md` | Full competition analysis: verified harness mechanics, why the public LB is stuck at 0.10–0.15, ranked levers, and the plan toward 0.50. |

## Key verified facts (harness source, not README)

- Public LB = exactly 58 hidden tasks; 0.50 = 29 solved. Hidden repos are private and unseen.
- ~120 tasks run sequentially under one 12 h cap (overrun currently errors the run) → ~5 min/task. `timeout_seconds` in `eval_config.yaml` also caps the Phase-2 grading pytest.
- `thinking_budget` is never forwarded to vLLM; only `include_thoughts: false` turns thinking off.
- Any non-timeout exception in the agent loop (bare `{var}` in a prompt, unregistered tool name, malformed tool JSON, context overflow, workflow-agent root + compaction) discards the patch even after `submit_patch`.
- After `submit_patch` the next text-only reply ends the session → submit once, last.
- Graph/embedding tools are net negative (no async nodes, collapsed embeddings, uncapped output); grep on issue identifiers wins.
- LoRA adapters are currently a silent no-op on the scorer (vLLM double-registration bug).

## Reproduce

```bash
# Python >= 3.12 with the wheelhouse wheels installed (see tools/preflight.py docstring)
python tools/preflight.py submission_v1 --zip submission_v1.zip
python tools/make_notebook.py
kaggle kernels push -p kaggle_notebook
```

## Win plan (Nov 4)

`plan/WIN_PLAN.md` is the live roadmap: leaderboard math, the 66% budget-wall diagnosis, ranked levers, the v2 bundle (preflight-verified on adk_submission 0.2.13 / swegemma 0.2.11), the submission ladder, the LoRA SFT track, paper-track outline, and the slot calendar. Notebook builder: `kaggle_notebook/gemma4-swe-agent-v2-budget.ipynb` (CPU, emits submission.zip). Preflight for the current wheelhouse: `tools/preflight_v2.py`.
