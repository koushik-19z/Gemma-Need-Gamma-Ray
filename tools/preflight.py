"""Offline preflight for a Gemma 4 Developer Agent submission directory.

Runs with the pinned wheels (google-adk 1.36.1, adk_submission 0.2.11, swegemma 0.2.7):
    E:\\Claude code\\gemma4\\venv313\\Scripts\\python.exe tools\\preflight.py <submission_dir> [--zip out.zip]

Checks:
  1. file extensions / symlinks / size (validate_directory with the competition limits)
  2. single declared model == gemma-4-31b-it-qat-w4a16-ct (validate_single_declared_model)
  3. compile_submission with the 9 real tool names + a stub model registry
  4. every LlmAgent has include_thoughts explicitly set and all 9 tools registered
  5. no bare {identifier} placeholders except {problem_description} / {hints?} in any .md/.txt/.yaml
  6. eval_config.yaml present with the 4 keys and sane values
  7. optional: build the zip with agent.yaml at the root
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

import yaml

ALLOWED_TOOLS = [
    'run_command', 'read_file', 'write_file', 'edit_file', 'submit_patch', 'get_status',
    'get_code_neighbors', 'search_similar_code', 'get_code_subgraph',
]
MODEL = 'gemma-4-31b-it-qat-w4a16-ct'
PLACEHOLDER_OK = {'problem_description', 'problem_description?', 'hints?'}
PLACEHOLDER_RE = re.compile(r'\{+([^{}]*)\}+')


def fail(msg: str) -> None:
    print(f'FAIL: {msg}')
    sys.exit(1)


def warn(msg: str) -> None:
    print(f'WARN: {msg}')


def check_placeholders(root: Path) -> None:
    bad = []
    for p in list(root.rglob('*.md')) + list(root.rglob('*.txt')) + list(root.rglob('*.yaml')) + list(root.rglob('*.yml')):
        txt = p.read_text(encoding='utf-8', errors='replace')
        for m in PLACEHOLDER_RE.finditer(txt):
            inner = m.group(1).strip()
            name = inner.rstrip('?')
            # ADK only substitutes valid state names: identifier or app:/user:/temp: + identifier
            if re.fullmatch(r'(app:|user:|temp:)?[A-Za-z_][A-Za-z0-9_]*', name):
                if inner not in PLACEHOLDER_OK:
                    bad.append((p.relative_to(root).as_posix(), m.group(0)))
    if bad:
        for f, ph in bad:
            print(f'  placeholder {ph} in {f}')
        fail('bare {identifier} placeholders would raise KeyError at model-call time (use {name?} or remove)')
    print('OK  placeholders: only allowed session-state keys used')


def walk_agent_yamls(root: Path) -> list[Path]:
    out = []
    for p in root.rglob('*.y*ml'):
        if p.name == 'eval_config.yaml' or 'configs' in p.relative_to(root).parts:
            continue
        out.append(p)
    return out


def check_agent_yamls(root: Path) -> None:
    from adk_submission.yaml_loader import load_yaml
    from adk_submission.limits import SubmissionLimits
    for p in walk_agent_yamls(root):
        try:
            cfg = load_yaml(p, root, limits=SubmissionLimits())
        except Exception as e:  # noqa: BLE001
            fail(f'{p}: cannot load yaml: {e}')
        if not isinstance(cfg, dict):
            continue
        agent_class = cfg.get('agent_class') or 'LlmAgent'
        if agent_class != 'LlmAgent':
            if p.name == 'agent.yaml':
                fail('root agent must be an LlmAgent (workflow roots crash on compaction and re-run on every nudge)')
            continue
        if cfg.get('model') != MODEL:
            fail(f'{p}: model must be exactly {MODEL!r}')
        gcc = cfg.get('generate_content_config') or {}
        tc = (gcc.get('thinking_config') or {}) if isinstance(gcc, dict) else {}
        if tc.get('include_thoughts') is None:
            fail(f'{p}: set thinking_config.include_thoughts explicitly (organizer default turns thinking ON)')
        if 'thinking_level' in tc:
            fail(f'{p}: never set thinking_level (maps to reasoning_effort)')
        if tc.get('thinking_budget') == 0:
            fail(f'{p}: thinking_budget 0 is a schema error')
        mot = gcc.get('max_output_tokens') if isinstance(gcc, dict) else None
        if mot is None:
            warn(f'{p}: no max_output_tokens -> organizer default 16384 leaves only ~16k prompt tokens')
        elif mot > 8192:
            warn(f'{p}: max_output_tokens {mot} leaves only {32768 - mot} prompt tokens')
        tools = cfg.get('tools') or []
        names = [t for t in tools if isinstance(t, str)]
        missing = [t for t in ALLOWED_TOOLS if t not in names]
        if missing:
            warn(f'{p}: tools not registered {missing}; a hallucinated call to one of them raises ValueError and DISCARDS the patch. Register all 9 and ban by prompt.')
        for t in names:
            if t not in ALLOWED_TOOLS:
                fail(f'{p}: unknown tool {t!r} (run_skill_script/load_skill must never be listed)')
        for t in tools:
            if isinstance(t, dict) and 'agent_tool' in t:
                if t['agent_tool'].get('skip_summarization') is True:
                    warn(f'{p}: skip_summarization true ends the parent invocation after the tool returns (costs a nudge)')
        for s in cfg.get('skills') or []:
            sp = root / s
            if not sp.is_dir():
                fail(f'{p}: skill dir {s} missing (path is root-relative)')
            fm = (sp / 'SKILL.md').read_text(encoding='utf-8')
            m = re.search(r'^name:\s*(\S+)', fm, re.M)
            if not m or m.group(1) != sp.name or not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', sp.name):
                fail(f'{p}: skill {s}: dir name must equal frontmatter name and be kebab-case')
            for f in sp.rglob('*'):
                if f.is_file() and f.suffix not in {'.md', '.py', '.txt', '.json', '.yaml', '.yml'}:
                    fail(f'skill file {f} has a disallowed extension (.sh is rejected)')
    print('OK  agent yamls: model alias, thinking flag, tool names')


def check_eval_config(root: Path) -> None:
    p = root / 'eval_config.yaml'
    if not p.exists():
        warn('no eval_config.yaml -> scorer defaults: 60 min/task, no tool cap -> can overrun 12h')
        return
    cfg = yaml.safe_load(p.read_text(encoding='utf-8'))
    ev = cfg.get('evaluation', cfg)
    for k in ('timeout_seconds', 'max_tool_calls', 'max_time_minutes', 'max_turns'):
        if k not in ev:
            warn(f'eval_config.yaml missing {k}')
    if ev.get('timeout_seconds', 300) < 300:
        fail('timeout_seconds < 300 also caps the Phase-2 verification pytest and can zero correct patches')
    tm = float(ev.get('max_time_minutes', 60))
    worst_h = (120 * (tm + 1.0) + 13) / 60
    print(f'    worst-case wall clock at 120 tasks: {worst_h:.1f} h (cap {tm} min + ~1 min setup + 13 min boot)')
    if worst_h > 11.5:
        fail('max_time_minutes too large: every-task-at-cap worst case exceeds the 12h run limit')
    print('OK  eval_config.yaml')


def compile_check(root: Path) -> None:
    from adk_submission import compile_submission, discover_adapters
    from adk_submission.discovery import validate_directory
    from adk_submission.registry import ModelRegistry
    from swegemma.config import build_submission_limits, ALLOWED_ADAPTER_EXTENSIONS
    from swegemma.models.discovery import validate_single_declared_model

    limits, gen_constraints = build_submission_limits()
    sub = validate_directory(root, limits)
    print(f'OK  validate_directory: {sub.config_path.name} at root')
    declared = validate_single_declared_model(root)
    if declared != MODEL:
        fail(f'declared model {declared!r} != {MODEL!r}')
    print(f'OK  single declared model: {declared}')
    adapters = discover_adapters(str(root), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
    n_ad = len(getattr(adapters, 'adapters', {}) or {}) if adapters is not None else 0
    if n_ad:
        warn(f'{n_ad} adapters discovered: adapters are currently a silent no-op on the scorer and the official sample with adapters FAILED')

    # stub tools with the real names; stub model registry
    def mk(name):
        def _f(**kwargs):
            return json.dumps({'status': 'ok', 'tool': name})
        _f.__name__ = name
        return _f
    tools = {n: mk(n) for n in ALLOWED_TOOLS}

    models = ModelRegistry()
    registered = False
    for meth in ('register', 'register_model', 'add'):
        if hasattr(models, meth):
            try:
                getattr(models, meth)(MODEL, MODEL)
                registered = True
                break
            except TypeError:
                continue
    if not registered:
        fail('could not populate ModelRegistry stub; inspect adk_submission.registry.ModelRegistry')

    agent = compile_submission(
        submission_dir=root,
        tool_registry=tools,
        model_registry=models,
        limits=limits,
        generation_constraints=gen_constraints,
        adapter_manifest=adapters,
    )
    print(f'OK  compile_submission -> root agent {agent.name!r} ({type(agent).__name__})')

    def walk(a, depth=0):
        kids = list(getattr(a, 'sub_agents', []) or [])
        tl = getattr(a, 'tools', None) or []
        tnames = []
        for t in tl:
            tnames.append(getattr(t, 'name', None) or getattr(t, '__name__', type(t).__name__))
        print('    ' + '  ' * depth + f'- {a.name} [{type(a).__name__}] tools={tnames}')
        for k in kids:
            walk(k, depth + 1)
    walk(agent)


def build_zip(root: Path, out: Path) -> None:
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(root.rglob('*')):
            if f.is_file():
                if '__pycache__' in f.parts or f.suffix in {'.pyc'}:
                    continue
                zf.write(f, f.relative_to(root).as_posix())
    with zipfile.ZipFile(out) as zf:
        names = zf.namelist()
    if 'agent.yaml' not in names:
        fail('agent.yaml not at zip root')
    print(f'OK  wrote {out} ({out.stat().st_size} bytes, {len(names)} files)')


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    root = Path(sys.argv[1]).resolve()
    if not root.is_dir():
        fail(f'{root} is not a directory')
    stray = [p for p in root.rglob('*') if p.is_file() and p.suffix.lower() not in {'.yaml', '.yml', '.md', '.txt', '.py', '.json', '.safetensors'}]
    if stray:
        fail(f'disallowed files: {[s.relative_to(root).as_posix() for s in stray]}')
    print('OK  extensions')
    check_placeholders(root)
    check_agent_yamls(root)
    check_eval_config(root)
    compile_check(root)
    if '--zip' in sys.argv:
        build_zip(root, Path(sys.argv[sys.argv.index('--zip') + 1]).resolve())
    print('PREFLIGHT PASSED')


if __name__ == '__main__':
    main()
