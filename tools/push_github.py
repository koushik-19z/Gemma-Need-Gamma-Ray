"""Push a folder to GitHub as a single commit using the REST Git Data API (no local git needed).

Token comes from the GH_TOKEN environment variable; it is never written to disk or printed.

Usage:
  set GH_TOKEN=...   (PowerShell: $env:GH_TOKEN = "...")
  python tools/push_github.py <owner> <repo> <folder> "<commit message>" [--private|--public] [--branch main]
Creates the repo if it does not exist, then creates/updates <branch> with the folder contents.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = 'https://api.github.com'
TOKEN = os.environ.get('GH_TOKEN')
if not TOKEN:
    print('GH_TOKEN not set'); sys.exit(2)


def req(method: str, path: str, body: dict | None = None, ok=(200, 201)):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(API + path, data=data, method=method, headers={
        'Authorization': f'Bearer {TOKEN}',
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'gemma4-push',
        'Content-Type': 'application/json',
    })
    try:
        with urllib.request.urlopen(r) as resp:
            txt = resp.read().decode()
            return resp.status, (json.loads(txt) if txt else {})
    except urllib.error.HTTPError as e:
        txt = e.read().decode()
        return e.code, (json.loads(txt) if txt else {})


def main():
    owner, repo, folder, message = sys.argv[1:5]
    private = '--public' not in sys.argv
    branch = sys.argv[sys.argv.index('--branch') + 1] if '--branch' in sys.argv else 'main'
    folder = Path(folder).resolve()

    st, info = req('GET', f'/repos/{owner}/{repo}')
    if st == 404:
        st, info = req('POST', '/user/repos', {
            'name': repo, 'private': private, 'auto_init': False,
            'description': 'Kaggle: Google - The Gemma 4 Developer Agent Competition (declarative ADK SWE agent)'})
        if st not in (200, 201):
            print('create repo failed', st, info); sys.exit(1)
        print(f'created repo {owner}/{repo} (private={private})')
    elif st != 200:
        print('repo lookup failed', st, info); sys.exit(1)
    else:
        print(f'repo exists: {info.get("html_url")} private={info.get("private")}')

    # existing branch head (if any)
    st, ref = req('GET', f'/repos/{owner}/{repo}/git/ref/heads/{branch}')
    parent_sha = ref['object']['sha'] if st == 200 else None

    # blobs
    tree = []
    skip_dirs = {'.git', '__pycache__', '.ipynb_checkpoints'}
    for p in sorted(folder.rglob('*')):
        if not p.is_file() or any(part in skip_dirs for part in p.parts):
            continue
        rel = p.relative_to(folder).as_posix()
        raw = p.read_bytes()
        try:
            content = raw.decode('utf-8'); enc = 'utf-8'
        except UnicodeDecodeError:
            content = base64.b64encode(raw).decode(); enc = 'base64'
        st, blob = req('POST', f'/repos/{owner}/{repo}/git/blobs', {'content': content, 'encoding': enc})
        if st != 201:
            print('blob failed', rel, st, blob); sys.exit(1)
        tree.append({'path': rel, 'mode': '100644', 'type': 'blob', 'sha': blob['sha']})
        print(f'  blob {len(raw):7d}  {rel}')

    st, tr = req('POST', f'/repos/{owner}/{repo}/git/trees', {'tree': tree})
    if st != 201:
        print('tree failed', st, tr); sys.exit(1)
    body = {'message': message, 'tree': tr['sha']}
    if parent_sha:
        body['parents'] = [parent_sha]
    st, commit = req('POST', f'/repos/{owner}/{repo}/git/commits', body)
    if st != 201:
        print('commit failed', st, commit); sys.exit(1)
    if parent_sha:
        st, out = req('PATCH', f'/repos/{owner}/{repo}/git/refs/heads/{branch}', {'sha': commit['sha'], 'force': False})
    else:
        st, out = req('POST', f'/repos/{owner}/{repo}/git/refs', {'ref': f'refs/heads/{branch}', 'sha': commit['sha']})
    if st not in (200, 201):
        print('ref update failed', st, out); sys.exit(1)
    print(f'pushed {len(tree)} files as commit {commit["sha"][:10]} to https://github.com/{owner}/{repo}/tree/{branch}')


if __name__ == '__main__':
    main()
