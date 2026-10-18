"""Build and push Kaggle eval kernels, and package submission.zip files.

Usage:
  python build.py eval <config.json> [--push]   # build kaggle/eval/out/<slug>/ from an eval config
  python build.py zip <bundle_dir>              # write dist/<bundle>.zip after validating it

Eval config JSON (see evals/*.json):
  {"slug": "g4-eval-v0", "backend": "gemini", "runs": [{"name": ..., "bundle": ..., "split": ..., "eval_override": {...}}], ...}
"""
import base64, io, json, os, pathlib, shutil, subprocess, sys, tarfile, zipfile

ROOT = pathlib.Path(__file__).resolve().parent
SUBS = ROOT / "submissions"
ALLOWED_EXT = {".yaml", ".yml", ".md", ".txt", ".py", ".json", ".safetensors"}
MAX_BYTES = 3 * 1024 ** 3
PY312_IMAGE = "gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461"


def validate_bundle(d: pathlib.Path):
    roots = [p for p in ("agent.yaml", "agent.yml", "root_agent.yaml", "root_agent.yml") if (d / p).exists()]
    assert len(roots) == 1, f"{d}: need exactly one root agent config, found {roots}"
    total = 0
    for p in d.rglob("*"):
        assert not p.is_symlink(), f"symlink not allowed: {p}"
        if p.is_file():
            assert p.suffix in ALLOWED_EXT, f"extension not allowed: {p}"
            total += p.stat().st_size
    assert total < MAX_BYTES, "bundle too large"


def bundles_tgz(names, skip_weights=False):
    """skip_weights: leave adapter weights out (too big to embed); the eval config's bundle_overlay supplies them."""
    buf = io.BytesIO()
    no_weights = (lambda ti: None if ti.name.endswith(".safetensors") else ti) if skip_weights else None
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for n in sorted(set(names)):
            validate_bundle(SUBS / n)
            tf.add(SUBS / n, arcname=n, filter=no_weights)
    return buf.getvalue()


def kaggle_user():
    out = subprocess.run([sys.executable, "-m", "kaggle", "config", "view"], capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.strip().startswith("- username:"):
            return line.split(":", 1)[1].strip()
    return os.environ.get("KAGGLE_USERNAME") or "YOUR_KAGGLE_USERNAME"


def build_eval(cfg_path, push):
    cfg = json.loads(pathlib.Path(cfg_path).read_text())
    status = json.loads((ROOT / "evals" / "task_status.json").read_text())
    for r in cfg["runs"]:  # named task sets from the gold/empty runs, e.g. "split": "clean"
        if r["split"] in status:
            r["split"] = "ids:" + ",".join(status[r["split"]])
    tpl = (ROOT / "kaggle" / "eval" / "run_template.py").read_text(encoding="utf-8")
    code = (tpl.replace("__RUN_CFG_B64__", base64.b64encode(json.dumps(cfg).encode()).decode())
               .replace("__BUNDLES_B64__", base64.b64encode(bundles_tgz([*(r["bundle"] for r in cfg["runs"]), *cfg.get("probe_bundles", [])],
                                                                 skip_weights=bool(cfg.get("bundle_overlay")))).decode()))
    compile(code, "run.py", "exec")  # fail locally, not after a Kaggle queue
    out = ROOT / "kaggle" / "eval" / "out" / cfg["slug"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "run.py").write_text(code, encoding="utf-8", newline="\n")
    if cfg.get("box"):  # rented GPU box: copy run.py over and run it there, no Kaggle kernel
        print(f"built {out / 'run.py'} for the box")
        return
    gpu = cfg["backend"] == "vllm"
    meta = {
        "id": f"{kaggle_user()}/{cfg['slug']}", "title": cfg["slug"], "code_file": "run.py",
        "language": "python", "kernel_type": "script", "is_private": True,
        "enable_gpu": gpu, "enable_tpu": False, "enable_internet": not gpu,  # L4 is only allowed offline
        "dataset_sources": ["metric/gemma-4-developer-agent-wheelhouse", *cfg.get("extra_datasets", [])],
        "competition_sources": ["gemma-4-developer-agent"], "kernel_sources": [],
        "model_sources": ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"] if gpu else [],
    }
    if gpu:
        # 4x L4 is the scorer shape. The CLI value that resolves to 4x L4 on this Kaggle CLI is "l4x4";
        # "NvidiaL4" is silently accepted but lands on 2x Tesla T4 here, so run_template's GPU guard aborts.
        meta["machine_shape"] = cfg.get("machine_shape", "l4x4")
    # Kaggle's latest image moved to Python 3.13 (2026-10), but the wheelhouse has cp312-only wheels.
    meta["docker_image"] = cfg.get("docker_image", PY312_IMAGE)
    meta["docker_image_pinning_type"] = "original"
    (out / "kernel-metadata.json").write_text(json.dumps(meta, indent=1))
    print(f"built {out} ({(out / 'run.py').stat().st_size // 1024} KB)")
    if push:
        # Use the `kaggle` executable when present; `python -m kaggle` fails on installs that ship
        # only the console script (no kaggle.__main__).
        kaggle_exe = shutil.which("kaggle")
        base = [kaggle_exe] if kaggle_exe else [sys.executable, "-m", "kaggle"]
        cmd = base + ["kernels", "push", "-p", str(out)]
        if gpu:
            cmd += ["--accelerator", meta["machine_shape"]]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0 and gpu:
            # Older CLI releases reject --accelerator; retry without it (metadata machine_shape still applies).
            r = subprocess.run(base + ["kernels", "push", "-p", str(out)], capture_output=True, text=True)
        print((r.stdout or r.stderr or "").strip()[-500:])
        r.check_returncode()


def build_zip(bundle):
    d = SUBS / bundle
    validate_bundle(d)
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    zp = dist / f"{bundle}.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(d.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(d).as_posix())
    print(f"wrote {zp}")


if __name__ == "__main__":
    if sys.argv[1] == "eval":
        build_eval(sys.argv[2], "--push" in sys.argv)
    elif sys.argv[1] == "notebook":
        from build_notebook import build_notebook
        build_notebook(sys.argv[2], "--push" in sys.argv)
    elif sys.argv[1] == "zip":
        build_zip(sys.argv[2])
