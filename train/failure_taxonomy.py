"""Root-cause taxonomy of the clean-71 failures, from task_results.jsonl + traces/ only (no GPU).

usage: py train/failure_taxonomy.py [RUN_DIR ...]
Defaults to the two full-confirm run dirs shipped with this change.
"""
import collections, json, pathlib, re, sys

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_RUNS = [HERE.parent / "results" / "l4_full_confirm" / n
                for n in ("nb5_ctrl_full", "nb5_contract_full")]
RUNS = [pathlib.Path(p) for p in sys.argv[1:]] or DEFAULT_RUNS
REPRO = re.compile(r"python3?\s+-\s*(<|-c)")
LAST_EDIT = re.compile(r"(edit_file|sed -i|>\s*\S+\.py)")


def load(rd):
    rd = pathlib.Path(rd)
    rows = [json.loads(l) for l in (rd / "task_results.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    out = {}
    for r in rows:
        iid = r["instance_id"]
        tr = json.loads((rd / "traces" / f"trace_{iid}.json").read_text(encoding="utf-8"))
        turns, edit_turns, pytest_turns, repro_turns, submit_turns = 0, [], [], [], []
        for s in tr["steps"]:
            if s.get("source") != "agent":
                continue
            turns += 1
            for tc in s.get("tool_calls") or []:
                fn, a = tc.get("function_name"), (tc.get("arguments") or {})
                if fn == "edit_file":
                    edit_turns.append(turns)
                    continue
                cmd = str(a.get("command") or "")
                if "pytest" in cmd:
                    pytest_turns.append(turns)
                if REPRO.search(cmd):
                    repro_turns.append(turns)
                if fn == "submit_patch":
                    submit_turns.append(turns)
                if "sed -i" in cmd or re.search(r">\s*\S+\.py", cmd):
                    edit_turns.append(turns)
        patch = rd / "patches" / f"{iid}.patch"
        txt = patch.read_text(encoding="utf-8", errors="replace") if patch.exists() else ""
        out[iid] = dict(
            resolved=r["resolved"], size=r["agent_patch_size"], exit=r["test_exit_code"],
            dur=r["duration_seconds"], calls=r["tool_calls"], turns=turns,
            first_edit=edit_turns[0] if edit_turns else None,
            last_edit=edit_turns[-1] if edit_turns else None,
            n_edits=len(edit_turns), pytest=bool(pytest_turns), repro=bool(repro_turns),
            at_call=submit_turns[0] if submit_turns else None,
            files=[l[6:] for l in txt.splitlines() if l.startswith("+++ b/")],
            scratch=any(re.search(r"(repro|reproduce|scratch|tmp|test_issue)", f) for f in
                        [l[6:] for l in txt.splitlines() if l.startswith("+++ b/")]))
    return out


def classify(d):
    wall = d["calls"] >= 28 or d["dur"] >= 470
    if d["resolved"]:
        return "resolved"
    if wall and d["size"] == 0:
        return "A. wall reached, nothing shipped"
    if wall:
        return "B. wall reached with a patch in the tree"
    if d["size"] == 0:
        return "C. stopped early, nothing shipped"
    if d["exit"] == 2:
        return "D. patch broke test collection"
    if not d["pytest"] and not d["repro"]:
        return "E. shipped, never self-checked"
    return "F. self-checked, tests still failed"


def med(xs):
    xs = sorted(x for x in xs if x is not None)
    return xs[len(xs) // 2] if xs else None


A = load(RUNS[0])
print("== %s: failure classification (41 failures) ==" % RUNS[0].name)
for k, v in collections.Counter(classify(d) for d in A.values()).most_common():
    print(f"   {v:>3}  {k}")

print("\n== wall is the dominant stop reason ==")
wall = [d for d in A.values() if not d["resolved"] and (d["calls"] >= 28 or d["dur"] >= 470)]
print(f"   failures at the wall: {len(wall)} / 41   "
      f"(calls==28: {sum(1 for d in wall if d['calls'] >= 28)}, dur>=480: {sum(1 for d in wall if d['dur'] >= 480)})")
print(f"   of those, empty patch: {sum(1 for d in wall if d['size'] == 0)}; non-empty: {sum(1 for d in wall if d['size'])}")
print("\n== call budget actually used ==")
for grp, ds in (("resolved", [d for d in A.values() if d["resolved"]]),
                ("failed", [d for d in A.values() if not d["resolved"]])):
    u = [d["calls"] for d in ds]
    print(f"   {grp:<9} n={len(u)} mean {sum(u)/len(u):.1f}  median {med(u)}  max {max(u)}  "
          f"at cap(28): {sum(1 for c in u if c >= 28)}")

print("\n== when did the fix land (agent turn index, of ~24) ==")
for grp, ds in (("resolved", [d for d in A.values() if d["resolved"]]),
                ("failed", [d for d in A.values() if not d["resolved"]])):
    print(f"   {grp:<9} median turns {med([d['turns'] for d in ds])}  "
          f"median first edit {med([d['first_edit'] for d in ds])}  "
          f"median last edit {med([d['last_edit'] for d in ds])}  "
          f"median n_edits {med([d['n_edits'] for d in ds])}")

print("\n== for wall failures that DID ship a patch: was the patch already in place early? ==")
sub = [d for d in A.values() if not d["resolved"] and d["size"] and (d["calls"] >= 28 or d["dur"] >= 470)]
print(f"   n={len(sub)}  last edit at turn {med([d['last_edit'] for d in sub])} of {med([d['turns'] for d in sub])} turns")
early = [d for d in sub if d["last_edit"] and d["turns"] and d["last_edit"] <= d["turns"] - 4]
print(f"   of these, last edit >=4 turns before the end (i.e. kept burning calls afterwards): {len(early)}")
for d in sub:
    print(f"   {d['last_edit']}/{d['turns']} turns, {d['n_edits']} edits, {d['calls']} calls, {d['dur']:.0f}s")

print("\n== patch hygiene: scratch files shipped into the diff ==")
for iid, d in A.items():
    if d["scratch"] and not d["resolved"]:
        print(f"   {iid} (exit {d['exit']}): {d['files']}")

print("\n== does the second run agree? ==")
B = load(RUNS[1] if len(RUNS) > 1 else RUNS[0])
for k, v in collections.Counter(classify(d) for d in B.values()).most_common():
    print(f"   {v:>3}  {k}")
wb = [d for d in B.values() if not d["resolved"] and (d["calls"] >= 28 or d["dur"] >= 470)]
print(f"   failures at the wall: {len(wb)} / 41")
