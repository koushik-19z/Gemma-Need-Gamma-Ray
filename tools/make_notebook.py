"""Generate the Kaggle submission notebook from the submission_v1 bundle.

The notebook is self-contained: it embeds every bundle file as a string, writes them to
/kaggle/working/submission/, validates structure with the pinned harness wheels when they are
available (best effort), and zips to /kaggle/working/submission.zip with agent.yaml at the root.

Usage: python tools/make_notebook.py  -> writes kaggle_notebook/gemma4-swe-agent-v1.ipynb + kernel-metadata.json
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / 'submission_v1'
OUT = ROOT / 'kaggle_notebook'
OUT.mkdir(exist_ok=True)
SLUG = 'gemma4-swe-agent-v1'
USER = 'gwey1025'

files = {}
for p in sorted(BUNDLE.rglob('*')):
    if p.is_file() and '__pycache__' not in p.parts:
        files[p.relative_to(BUNDLE).as_posix()] = p.read_text(encoding='utf-8')


def md(src: str) -> dict:
    return {'cell_type': 'markdown', 'metadata': {}, 'source': src}


def code(src: str) -> dict:
    return {'cell_type': 'code', 'metadata': {}, 'execution_count': None, 'outputs': [], 'source': src}


intro = """# Gemma 4 Developer Agent — submission v1 ("safe-A+")

Declarative ADK agent for the **Google - The Gemma 4 Developer Agent Competition**.

Architecture (identical to the public 0.12–0.13 consensus, with every verified crash path closed and a 12 h-safe budget):

* **Root `swe_coder`** (LlmAgent, `gemma-4-31b-it-qat-w4a16-ct`, thinking off, T 0.3, `max_output_tokens` 6144) with all 9 harness tools registered
  (a hallucinated call to an *unregistered* tool raises a fatal `ValueError` in ADK 1.36.1 and discards the patch, so we register everything and ban misuse by prompt).
* **`code_analyzer`** read-only AgentTool (`include_contents: none`, `max_output_tokens` 2048) that returns a ≤200-word FILES / ROOT CAUSE / CHANGE / TEST FILE report.
* **`eval_config.yaml`**: `timeout_seconds 600` (this value is *also* the Phase-2 verification pytest timeout), `max_tool_calls 60`, `max_time_minutes 4.5`
  (worst case 120 × (4.5 + ~1 min setup) + 13 min vLLM boot ≈ 11.2 h < 12 h), `max_turns 150`.
* Prompt rules: identifier-first `git grep` localisation with a NO-MATCHES wrapper, narrow `read_file` windows, never `search_similar_code`,
  verbatim `edit_file` anchors, `py_compile` + ONE targeted test file tailed from `/tmp`, never touch tests/config files, `submit_patch` once as the last call.

This notebook only writes the YAML/Markdown bundle and zips it (CPU, seconds). Offline validation with the pinned wheels
(`google-adk 1.36.1`, `adk_submission 0.2.11`, `swegemma 0.2.7`) is done by `tools/preflight.py` in the repository.
"""

write_cell = "import json, os, shutil, zipfile\nfrom pathlib import Path\n\n" \
    "SUB = Path('/kaggle/working/submission')\n" \
    "if SUB.exists():\n    shutil.rmtree(SUB)\n" \
    "FILES = json.loads(r'''" + json.dumps(files, indent=1, ensure_ascii=False).replace("'''", "\\'\\'\\'") + "''')\n\n" \
    "for rel, content in FILES.items():\n" \
    "    p = SUB / rel\n    p.parent.mkdir(parents=True, exist_ok=True)\n    p.write_text(content, encoding='utf-8')\n" \
    "    print(f'{len(content):6d} chars  {rel}')\n"

check_cell = """# Best-effort structural validation with the pinned harness wheels (skipped if the wheelhouse is not attached).
import glob, subprocess, sys
WHEELHOUSE = '/kaggle/input/datasets/metric/gemma-4-developer-agent-wheelhouse'
ok = False
try:
    if os.path.isdir(WHEELHOUSE):
        small = [w for w in glob.glob(WHEELHOUSE + '/*.whl') if any(k in os.path.basename(w) for k in (
            'google_adk-', 'google_genai-', 'adk_submission-', 'adk_eval_core-', 'swegemma-'))]
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--no-deps', *small], check=False)
        from adk_submission.discovery import validate_directory
        from swegemma.config import build_submission_limits
        from swegemma.models.discovery import validate_single_declared_model
        limits, _ = build_submission_limits()
        sub = validate_directory(SUB, limits)
        model = validate_single_declared_model(SUB)
        assert model == 'gemma-4-31b-it-qat-w4a16-ct', model
        print('validate_directory OK:', sub.config_path.name, '| model:', model)
        ok = True
    else:
        print('wheelhouse not attached; skipping harness validation')
except Exception as e:
    print('validation skipped/failed (non-fatal):', type(e).__name__, e)

# Placeholder scan: only {problem_description} / {hints?} are safe session-state keys.
import re
bad = []
for p in SUB.rglob('*'):
    if p.suffix in {'.md', '.txt', '.yaml', '.yml'}:
        for m in re.finditer(r'\\{+([^{}]*)\\}+', p.read_text(encoding='utf-8')):
            inner = m.group(1).strip()
            if re.fullmatch(r'(app:|user:|temp:)?[A-Za-z_][A-Za-z0-9_]*', inner.rstrip('?')) and inner not in {'problem_description', 'problem_description?', 'hints?'}:
                bad.append((p.name, m.group(0)))
assert not bad, f'bare placeholders would KeyError at runtime: {bad}'
print('placeholder scan OK')
"""

zip_cell = """ALLOWED = {'.yaml', '.yml', '.md', '.txt', '.py', '.json', '.safetensors'}
ZIP = Path('/kaggle/working/submission.zip')
if ZIP.exists():
    ZIP.unlink()
with zipfile.ZipFile(ZIP, 'w', zipfile.ZIP_DEFLATED) as zf:
    for p in sorted(SUB.rglob('*')):
        if p.is_file():
            assert p.suffix.lower() in ALLOWED, p
            zf.write(p, p.relative_to(SUB).as_posix())
with zipfile.ZipFile(ZIP) as zf:
    names = zf.namelist()
    total = sum(i.file_size for i in zf.infolist())
assert 'agent.yaml' in names, names
print(f'submission.zip: {len(names)} files, {total} bytes unpacked')
for n in names:
    print('  ', n)
"""

nb = {
    'cells': [md(intro), code(write_cell), code(check_cell), code(zip_cell)],
    'metadata': {
        'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'},
        'language_info': {'name': 'python'},
    },
    'nbformat': 4,
    'nbformat_minor': 5,
}
(OUT / f'{SLUG}.ipynb').write_text(json.dumps(nb, indent=1, ensure_ascii=False), encoding='utf-8')
meta = {
    'id': f'{USER}/{SLUG}',
    'title': 'Gemma 4 SWE Agent v1 (safe-A+ bundle)',
    'code_file': f'{SLUG}.ipynb',
    'language': 'python',
    'kernel_type': 'notebook',
    'is_private': True,
    'enable_gpu': False,
    'enable_tpu': False,
    'enable_internet': False,
    'dataset_sources': ['metric/gemma-4-developer-agent-wheelhouse'],
    'competition_sources': ['gemma-4-developer-agent'],
    'kernel_sources': [],
    'model_sources': [],
}
(OUT / 'kernel-metadata.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
print('wrote', OUT / f'{SLUG}.ipynb', 'with', len(files), 'embedded files')
