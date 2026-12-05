"""nekodrop-store tools (Python 3.11+, standard library only).

    python tools/store.py validate            check plugins/ and mappings/ (pull requests)
    python tools/store.py build <out>         pack plugins/, fetch mappings/, write <out>/index.json
    python tools/store.py submission <dir>    turn an app submission (issue) into plugins/<id>/

The rules follow nekodrop's own checks (app/client/Plugins.cs in the nekodrop
repository); nekodrop checks every package again when it installs it. Nothing
here runs code from a module.
"""
import hashlib
import io
import json
import os
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = os.environ.get('GITHUB_REPOSITORY', 'zheznanohana/nekodrop-store')
ID = re.compile(r'^[a-z0-9][a-z0-9.-]{2,63}$')
VERSION = re.compile(r'^\d{1,4}(\.\d{1,4}){1,3}$')
SHA = re.compile(r'^[0-9a-f]{64}$')
GH_REPO = re.compile(r'^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}$')
KEY = re.compile(r'^[A-Za-z][A-Za-z0-9_]{0,31}$')
PERMISSIONS = {'lan', 'send-files', 'receive-files', 'notify', 'open-url', 'clipboard', 'internet'}
CATEGORIES = {'ui', 'protocol', 'account', 'integration', 'tool'}
SETTING_TYPES = {'switch', 'text', 'number', 'choice', 'folder', 'secret'}
MAX_PACKAGE = 512 * 1024 * 1024


class Bad(Exception):
    pass


def check_manifest(m, folder_id=None):
    """The store's rules: nekodrop's api 2 manifest, nothing reserved."""
    def need(cond, why):
        if not cond:
            raise Bad(why)
    need(isinstance(m, dict), 'plugin.json must be an object')
    need(m.get('api') == 2, '"api": 2 is required in the store')
    mid = m.get('id', '')
    need(isinstance(mid, str) and ID.match(mid), f'id "{mid}" must be 3-64 of a-z 0-9 . -')
    need(not mid.startswith('org.nekodrop.'), 'ids under org.nekodrop. are reserved')
    need(folder_id is None or folder_id == mid, f'the folder or file must be named after the id ({mid})')
    need(isinstance(m.get('version'), str) and VERSION.match(m['version']), 'version must look like 1.2.3')
    need(m.get('kind') == 'transport', 'kind must be "transport"')
    need(m.get('category', 'protocol') in CATEGORIES, 'unknown category')
    need(m.get('name'), 'name is missing')
    need(m.get('publisher'), 'publisher is missing (the store shows who made it)')
    entry = m.get('entry') or {}
    need(entry.get('type') in ('python', 'exe'), 'entry.type must be python or exe')
    target = entry.get('script' if entry.get('type') == 'python' else 'program', '')
    need(isinstance(target, str) and target and '..' not in target and not os.path.isabs(target), 'entry must be a file inside the module')
    perms = m.get('permissions') or []
    need(isinstance(perms, list) and all(p in PERMISSIONS for p in perms), f'permissions must be some of {sorted(PERMISSIONS)}')
    fw = m.get('firewall') or []
    need(len(fw) <= 8, 'at most 8 firewall rules')
    need(not fw or 'lan' in perms, 'firewall rules need the "lan" permission')
    for rule in fw:
        mt = re.match(r'^(tcp|udp):(\d{1,5})(?:-(\d{1,5}))?$', str(rule))
        need(mt and 1024 <= int(mt.group(2)) <= 65535 and (not mt.group(3) or int(mt.group(2)) <= int(mt.group(3)) <= 65535), f'firewall rule "{rule}"')
    settings = m.get('settings') or []
    need(isinstance(settings, list) and len(settings) <= 20, 'at most 20 settings')
    keys = set()
    for s in settings:
        need(isinstance(s, dict) and KEY.match(str(s.get('key', ''))) and s['key'] not in keys, f'setting key {s.get("key") if isinstance(s, dict) else s}')
        keys.add(s['key'])
        need(s.get('type') in SETTING_TYPES, f'setting {s["key"]}: unknown type')
        need(s.get('label'), f'setting {s["key"]}: label is missing')
        if s['type'] == 'choice':
            need(isinstance(s.get('options'), list) and 1 <= len(s['options']) <= 20, f'setting {s["key"]}: 1-20 options')
    return m


def read_package(data):
    """plugin.json from a package, after the same safety checks nekodrop makes."""
    if len(data) > MAX_PACKAGE:
        raise Bad('the package is too large')
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise Bad('not a zip / .nekoplugin')
    names = z.namelist()
    for n in names:
        if n.startswith('/') or '..' in n.split('/') or ':' in n or '\\' in n:
            raise Bad(f'unsafe path in the package: {n}')
    if 'plugin.json' not in names:
        raise Bad('no plugin.json at the root of the package')
    m = check_manifest(json.loads(z.read('plugin.json').decode('utf-8')))
    entry = m['entry'].get('script') or m['entry'].get('program')
    if entry.replace('\\', '/') not in names:
        raise Bad(f'the package has no {entry}')
    return m, z


def pack(folder):
    """A deterministic .nekoplugin of a module folder (sorted entries, fixed times)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for path in sorted(p for p in folder.rglob('*') if p.is_file()):
            rel = path.relative_to(folder).as_posix()
            if '__pycache__' in rel.split('/') or rel.startswith('.git'):
                continue
            info = zipfile.ZipInfo(rel, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, path.read_bytes())
    return buf.getvalue()


def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'nekodrop-store'})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read(MAX_PACKAGE + 1)
    if len(data) > MAX_PACKAGE:
        raise Bad('the package is too large')
    return data


def sources():
    """(id, kind, path) for every module folder and mapping."""
    items = []
    for d in sorted((ROOT / 'plugins').glob('*/')):
        if (d / 'plugin.json').exists():
            items.append((d.name, 'source', d))
    for f in sorted((ROOT / 'mappings').glob('*.json')):
        items.append((f.stem, 'mapping', f))
    ids = [i for i, _, _ in items]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise Bad(f'listed twice: {", ".join(sorted(dupes))}')
    return items


def load_mapping(path):
    m = json.loads(path.read_text(encoding='utf-8'))
    if not GH_REPO.match(str(m.get('repo', ''))):
        raise Bad(f'{path.name}: repo must be owner/name')
    if not re.match(r'^[A-Za-z0-9._-]{1,100}$', str(m.get('tag', ''))):
        raise Bad(f'{path.name}: tag')
    if not str(m.get('asset', '')).endswith('.nekoplugin'):
        raise Bad(f'{path.name}: asset must be a .nekoplugin')
    if not SHA.match(str(m.get('sha256', '')).lower()):
        raise Bad(f'{path.name}: sha256')
    m['download'] = f"https://github.com/{m['repo']}/releases/download/{m['tag']}/{m['asset']}"
    return m


def entry_for(mid, kind, path, offline=False):
    """(package bytes or None, index entry) for one module."""
    if kind == 'source':
        m = check_manifest(json.loads((path / 'plugin.json').read_text(encoding='utf-8')), mid)
        data = pack(path)
        read_package(data)
        sha = hashlib.sha256(data).hexdigest()
        tag = f"{m['id']}-{m['version']}"
        name = f"{tag}.nekoplugin"
        return data, {'manifest': m, 'download': f'https://github.com/{REPO}/releases/download/{tag}/{name}',
                      'sha256': sha, 'size': len(data), 'file': name, 'tag': tag}
    mp = load_mapping(path)
    if offline:
        return None, None
    data = fetch(mp['download'])
    sha = hashlib.sha256(data).hexdigest()
    if sha != mp['sha256'].lower():
        raise Bad(f'{mid}: the release asset does not match the reviewed sha256')
    m, _ = read_package(data)
    if m['id'] != mid:
        raise Bad(f'{mid}: the package is {m["id"]}')
    return None, {'manifest': m, 'download': mp['download'], 'sha256': sha, 'size': len(data), 'repo': mp['repo']}


def cmd_validate():
    problems = []
    for mid, kind, path in sources():
        try:
            entry_for(mid, kind, path)
            print(f'ok  {mid} ({kind})')
        except (Bad, ValueError, OSError) as e:
            problems.append(f'{mid}: {e}')
    for p in problems:
        print('FAIL ' + p)
    return 1 if problems else 0


def cmd_build(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    plugins = []
    for mid, kind, path in sources():
        data, entry = entry_for(mid, kind, path)
        if data is not None:
            (out / entry['file']).write_bytes(data)
        plugins.append(entry)
    index = {'format': 1, 'plugins': plugins}
    (out / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{len(plugins)} modules')
    return 0


def cmd_submission(workdir):
    """
    From an issue made by the app's Submit button: the form fields (id,
    version, sha256) and the attached package come in ISSUE_BODY. The package
    must be a GitHub attachment, match the sha256 and the fields, and pass the
    checks; it is unpacked into plugins/<id>/ for a pull request.
    """
    body = os.environ.get('ISSUE_BODY', '')
    def field(name):
        mt = re.search(r'###\s*' + re.escape(name) + r'\s*\n+\s*([^\n]+)', body)
        return mt.group(1).strip() if mt else ''
    mid, version, sha = field('Module id'), field('Version'), field('SHA-256').lower()
    if not ID.match(mid) or not VERSION.match(version) or not SHA.match(sha):
        raise Bad('the form needs the module id, version and SHA-256 (the app fills them in)')
    links = re.findall(r'https://github\.com/user-attachments/files/\d+/[A-Za-z0-9._-]+\.zip', body)
    if len(links) != 1:
        raise Bad('attach exactly one package (the .nekoplugin.zip the app made)')
    data = fetch(links[0])
    if hashlib.sha256(data).hexdigest() != sha:
        raise Bad('the attached file does not match the SHA-256 in the form')
    m, z = read_package(data)
    if m['id'] != mid or m['version'] != version:
        raise Bad(f'the package is {m["id"]} {m["version"]}, the form says {mid} {version}')
    if (ROOT / 'mappings' / f'{mid}.json').exists():
        raise Bad(f'{mid} is listed as a mapping; update the mapping instead')
    target = ROOT / 'plugins' / mid
    if target.exists():
        for p in sorted(target.rglob('*'), reverse=True):
            p.unlink() if p.is_file() else p.rmdir()
    target.mkdir(parents=True)
    for n in z.namelist():
        if n.endswith('/'):
            continue
        dest = target / n
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(z.read(n))
    Path(workdir, 'submission.env').write_text(f'ID={mid}\nVERSION={version}\n', encoding='utf-8')
    print(f'submission {mid} {version} unpacked into plugins/{mid}')
    return 0


if __name__ == '__main__':
    try:
        if len(sys.argv) >= 2 and sys.argv[1] == 'validate':
            sys.exit(cmd_validate())
        if len(sys.argv) >= 3 and sys.argv[1] == 'build':
            sys.exit(cmd_build(sys.argv[2]))
        if len(sys.argv) >= 3 and sys.argv[1] == 'submission':
            sys.exit(cmd_submission(sys.argv[2]))
    except Bad as e:
        print('FAIL ' + str(e))
        sys.exit(1)
    print(__doc__)
    sys.exit(2)
