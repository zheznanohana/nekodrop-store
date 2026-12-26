"""nekodrop-store tools (Python 3.11+, standard library only).

    python tools/store.py validate            check plugins/, mappings/, themes/ and experiments/ (pull requests)
    python tools/store.py build <out>         pack plugins/, fetch mappings/, list themes/ and experiments/, write <out>/index.json
    python tools/store.py submission <dir>    turn an app submission (issue) into plugins/<id>/

The rules follow nekodrop's own checks (app/NekoDrop.Core/Modules/Plugins.cs
and rust/crates/nekodrop-contracts/src/plugin_manifest.rs in the nekodrop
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
ENTRY = re.compile(r'^[A-Za-z0-9_.\-/\\]{1,120}$')
MIN_STORE_API = 2
MAX_STORE_API = 3
V2_KINDS = {'transport'}
V3_KINDS = {'transport', 'integration'}
PERMISSIONS = {'lan', 'send-files', 'receive-files', 'notify', 'open-url', 'clipboard', 'internet',
               'bluetooth', 'ancs', 'wifi', 'local-apps', 'clipboard-read', 'dialog',
               'service-state', 'send-urls', 'network-events', 'ui-bar', 'ui-menu'}
V3_ONLY_PERMISSIONS = {'ancs', 'service-state', 'send-urls', 'network-events', 'ui-bar', 'ui-menu'}
# The nekodrop each of these came with; older versions refuse a manifest that names them.
PERMISSION_SINCE = {
    'bluetooth': (2, 8, 0),
    'ancs': (3, 5, 9),
    'wifi': (2, 8, 0),
    'local-apps': (2, 8, 0),
    'clipboard-read': (2, 8, 0),
    'dialog': (2, 8, 6),
    'service-state': (3, 0, 0),
    'send-urls': (3, 0, 0),
    'network-events': (3, 0, 0),
    'ui-bar': (3, 2, 0),
    'ui-menu': (3, 2, 0),
}
CAPABILITIES = {'send-urls', 'dynamic-network', 'radio-yield', 'qr-pairing', 'relay-eligible'}
CATEGORIES = {'ui', 'protocol', 'account', 'integration', 'tool'}
SETTING_TYPES = {'switch', 'text', 'number', 'choice', 'folder', 'secret'}
MAX_PACKAGE = 512 * 1024 * 1024
MAX_PACKAGE_ENTRIES = 20000
MAX_MANIFEST_JSON = 64 * 1024

# Themes (nekodrop's app/client/Theme.cs): a .nekotheme is one JSON file or a ZIP
# with theme.json, optional sandboxed styles.xaml or v3 styles.css, images in assets/ and fonts
# in fonts/. The store is stricter than the app: nothing else may be inside.
THEME_ID = re.compile(r'^[a-z0-9][a-z0-9_-]{0,47}$')
THEME_RESERVED = {'system', 'auto', 'colourful', 'blue', 'indigo', 'teal', 'rose', 'ink', 'comic', 'macos', 'default', 'custom'}
THEME_IMAGES = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.ico'}
THEME_FONTS = {'.ttf', '.otf'}
PREVIEW_IMAGES = {'preview.png', 'preview.jpg', 'preview.jpeg', 'preview.webp'}
MAX_THEME_JSON = 256 * 1024
MAX_THEME_PACK = 16 * 1024 * 1024
MAX_THEME_ENTRIES = 64
MAX_THEME_ASSET = 4 * 1024 * 1024
MAX_THEME_FONT = 12 * 1024 * 1024  # same as the app: a font with Chinese glyphs is large
MAX_THEME_XAML = 256 * 1024
MAX_PREVIEW = 2 * 1024 * 1024
# styles.xaml may only describe looks. nekodrop's XAML sandbox (ThemeXamlSandbox.cs)
# enforces its whitelist on install; the store also refuses these outright.
XAML_FORBIDDEN = re.compile(r'<!DOCTYPE|<!ENTITY|ObjectDataProvider|x:Code|x:Class|XamlReader|'
                            r'System\.(?:IO|Diagnostics|Reflection|Net|Runtime)|\bProcess\b|'
                            r'(?:https?|file|ftp|pack)://(?!schemas\.microsoft\.com/winfx/2006/xaml)', re.IGNORECASE)


class Bad(Exception):
    pass


def check_manifest(m, folder_id=None):
    """The store's rules: nekodrop's api 2/3 manifest with a native .exe entry, nothing reserved."""
    def need(cond, why):
        if not cond:
            raise Bad(why)
    need(isinstance(m, dict), 'plugin.json must be an object')
    api = m.get('api')
    need(isinstance(api, int) and not isinstance(api, bool) and MIN_STORE_API <= api <= MAX_STORE_API,
         '"api": 2 or 3 is required in the store')
    mid = m.get('id', '')
    need(isinstance(mid, str) and ID.match(mid), f'id "{mid}" must be 3-64 of a-z 0-9 . -')
    need(not mid.startswith('org.nekodrop.'), 'ids under org.nekodrop. are reserved')
    need(folder_id is None or folder_id == mid, f'the folder or file must be named after the id ({mid})')
    need(isinstance(m.get('version'), str) and VERSION.match(m['version']), 'version must look like 1.2.3')
    allowed_kinds = V3_KINDS if api >= 3 else V2_KINDS
    need(m.get('kind') in allowed_kinds, f'kind must be one of {sorted(allowed_kinds)} for api {api}')
    need(m.get('category', 'protocol') in CATEGORIES, 'unknown category')
    need(m.get('name'), 'name is missing')
    need(m.get('publisher'), 'publisher is missing (the store shows who made it)')
    raw_min = m.get('minNekodrop')
    if raw_min is not None and raw_min != '':
        need(isinstance(raw_min, str) and VERSION.match(raw_min.strip()), 'minNekodrop must look like 3.0.0')
        low = (tuple(map(int, raw_min.strip().split('.'))) + (0, 0, 0))[:4]
    else:
        low = (0, 0, 0, 0)
    if api >= 3:
        need(low >= (3, 0, 0, 0), 'api 3 modules need "minNekodrop": "3.0.0" or later')
    entry = m.get('entry')
    need(isinstance(entry, dict), '"entry" is missing')
    need(entry.get('type') == 'exe', 'entry.type must be "exe" (Python script plugins are no longer supported)')
    target = entry.get('program', '')
    need(isinstance(target, str) and ENTRY.match(target) and '..' not in target and ':' not in target
         and not target.startswith(('/', '\\')), 'entry.program must be a relative file inside the module')
    need(target.lower().endswith('.exe'), 'entry.program must be an .exe file')
    args = entry.get('args')
    if args is not None:
        need(isinstance(args, list) and len(args) <= 16 and all(isinstance(a, str) and len(a) <= 200 for a in args),
             'entry.args must be a list of at most 16 strings (<= 200 chars each)')
    perms = m.get('permissions')
    if perms is None:
        perms = []
    need(isinstance(perms, list) and all(isinstance(p, str) and p in PERMISSIONS for p in perms),
         f'permissions must be some of {sorted(PERMISSIONS)}')
    if api == 2:
        v3_used = sorted(p for p in set(perms) if p in V3_ONLY_PERMISSIONS)
        need(not v3_used, f'permissions {v3_used} require "api": 3')
    need('ancs' not in perms or 'bluetooth' in perms, 'ancs requires bluetooth')
    for p in perms:
        since = PERMISSION_SINCE.get(p)
        if since is not None:
            need(low >= (since + (0,))[:4], f'"{p}" needs "minNekodrop": "{".".join(map(str, since))}" or later')
    caps = m.get('capabilities')
    if caps is not None:
        need(api >= 3, '"capabilities" requires "api": 3')
        need(isinstance(caps, list) and all(isinstance(c, str) and c in CAPABILITIES for c in caps),
             f'capabilities must be some of {sorted(CAPABILITIES)}')
    reqs = m.get('requires')
    if reqs is not None:
        need(isinstance(reqs, list) and all(isinstance(r, str) and ID.match(r) for r in reqs),
             'requires must be a list of plugin ids')
    fw = m.get('firewall') or []
    need(isinstance(fw, list) and len(fw) <= 8, 'at most 8 firewall rules')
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
        if 'maxLength' in s and s['maxLength'] is not None:
            ml = s['maxLength']
            need(isinstance(ml, int) and not isinstance(ml, bool) and 1 <= ml <= 2000, f'setting {s["key"]}: maxLength must be 1-2000')
        if s['type'] == 'choice':
            need(isinstance(s.get('options'), list) and 1 <= len(s['options']) <= 20, f'setting {s["key"]}: 1-20 options')
            vals = set()
            for opt in s['options']:
                need(isinstance(opt, dict) and isinstance(opt.get('value'), str) and 0 < len(opt['value'].strip()) <= 64
                     and opt['value'].strip() not in vals and opt.get('label'),
                     f'setting {s["key"]}: invalid choice option')
                vals.add(opt['value'].strip())
    return m


def read_package(data):
    """plugin.json from a package, after the same safety checks nekodrop makes."""
    if len(data) > MAX_PACKAGE:
        raise Bad('the package is too large')
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise Bad('not a zip / .nekoplugin')
    infos = z.infolist()
    if len(infos) > MAX_PACKAGE_ENTRIES:
        raise Bad(f'at most {MAX_PACKAGE_ENTRIES} entries in a package')
    names = [i.filename for i in infos]
    for n in names:
        if n.startswith('/') or '..' in n.split('/') or ':' in n or '\\' in n:
            raise Bad(f'unsafe path in the package: {n}')
    if 'plugin.json' not in names:
        raise Bad('no plugin.json at the root of the package')
    if z.getinfo('plugin.json').file_size > MAX_MANIFEST_JSON:
        raise Bad('plugin.json is too large')
    m = check_manifest(json.loads(z.read('plugin.json').decode('utf-8')))
    entry = m['entry']['program']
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


def check_theme_manifest(m, folder_id):
    def need(cond, why):
        if not cond:
            raise Bad(why)
    need(isinstance(m, dict), 'theme.json must be an object')
    schema = m.get('schemaVersion')
    need(type(schema) is int and schema in (1, 2, 3), 'schemaVersion must be 1, 2 or 3')
    if schema == 3:
        need(isinstance(m.get('version'), str) and m['version'].strip() == m['version'] and m['version'],
             'schema 3 requires a nonempty version without surrounding whitespace')
        need(m.get('base', 'fluent') in ('fluent', 'framed'), 'invalid theme base')
        need(m.get('mode', 'auto') in ('auto', 'light', 'dark'), 'invalid theme mode')
        for palette in (m, m.get('light'), m.get('dark')):
            if isinstance(palette, dict) and isinstance(palette.get('colors'), dict):
                for color in palette['colors'].values():
                    if isinstance(color, str):
                        check_css_value(color.strip(), set())
    tid = m.get('id', '')
    need(isinstance(tid, str) and THEME_ID.match(tid), f'theme id "{tid}" must be 1-48 of a-z 0-9 _ -')
    need(tid not in THEME_RESERVED, f'"{tid}" is a built-in theme id')
    need(tid == folder_id, f'the folder must be named after the theme id ({tid})')
    name = m.get('name')
    if isinstance(name, dict):
        name = name.get('en') or next((v for v in name.values() if isinstance(v, str) and v.strip()), '')
    need(isinstance(name, str) and 0 < len(name.strip()) <= 80, 'name is missing or longer than 80 characters')
    need(isinstance(m.get('author', ''), str) and m.get('author', '').strip(), 'author is missing (the store shows who made it)')
    need(isinstance(m.get('version', ''), str), 'version must be text')
    return tid, name.strip(), m['author'].strip(), m.get('version', '').strip()


# Mirror the restricted stylesheet dialect in NekoDrop's packs_shared.rs.
# CSS is optional. Native GPUI uses the palette and geometry from theme.json.
CSS_PART = re.compile(r'\.nd-[a-zA-Z0-9-]+(?::(?:hover|focus|focus-visible|active|disabled|checked))*')
CSS_PROPS = set(('color background background-color background-image border border-color '
                 'border-width border-radius border-style box-shadow text-shadow font-size '
                 'font-weight letter-spacing padding gap outline-color fill stroke stroke-width').split())
CSS_FUNCS = set('rgb rgba hsl hsla linear-gradient radial-gradient var calc min max clamp'.split())


def check_css_value(value, images):
    if value.startswith('url(') and value.endswith(')'):
        uri = value[4:-1].strip().strip("'").strip('"')
        if not uri.startswith('nd-theme://') or uri.removeprefix("nd-theme://") not in images:
            raise Bad('styles.css: expected a packaged nd-theme:// image')
        return
    if not re.fullmatch(r'[A-Za-z0-9 #.,%()+-]{1,512}', value):
        raise Bad('styles.css: unsupported value')
    depth = 0
    for i, c in enumerate(value):
        if c == '(':
            name = re.search(r'[a-zA-Z-]*$', value[:i]).group()
            if name not in CSS_FUNCS or (name == 'var' and not value[i+1:].lstrip().startswith('--nd-')):
                raise Bad('styles.css: unsupported function or variable')
            depth += 1
        elif c == ')':
            depth -= 1
            if depth < 0:
                raise Bad('styles.css: unexpected closing parenthesis')
    if depth:
        raise Bad('styles.css: unbalanced parentheses')


def check_theme_css(data, images):
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        raise Bad('styles.css must be UTF-8')
    chunks = []
    start = 0
    while (comment := text.find('/*', start)) != -1:
        chunks.append(text[start:comment])
        end = text.find('*/', comment + 2)
        if end == -1:
            raise Bad('styles.css: unterminated comment')
        start = end + 2
    chunks.append(text[start:])
    text = ' '.join(chunks).strip()
    if not text:
        return
    if not text.endswith('}'):
        raise Bad('styles.css: unterminated rule')
    for rule in text[:-1].split('}'):
        selectors, sep, body = rule.strip().partition('{')
        if not sep:
            raise Bad('styles.css: missing rule body')
        for selector in selectors.split(','):
            if not selector.strip() or len(selector.encode()) > 240 or not all(
                    CSS_PART.fullmatch(part) for part in selector.split()):
                raise Bad('styles.css: unapproved selector')
        for decl in filter(None, map(str.strip, body.split(';'))):
            key, sep, value = decl.partition(':')
            if not sep or key.strip() not in CSS_PROPS:
                raise Bad('styles.css: unsupported property')
            check_css_value(value.strip(), images)


def read_theme(data, folder_id):
    """(id, name, author, version) of a .nekotheme, after the store's safety checks."""
    if not 0 < len(data) <= MAX_THEME_PACK:
        raise Bad('the theme must be between 1 byte and 16 MB')
    if not data.startswith(b'PK'):
        if len(data) > MAX_THEME_JSON:
            raise Bad('a single-file theme must be at most 256 KB')
        try:
            return check_theme_manifest(json.loads(data.decode('utf-8-sig')), folder_id)
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            raise Bad(f'not a JSON theme or a ZIP pack: {e}')
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise Bad('not a valid ZIP theme pack')
    infos = z.infolist()
    if len(infos) > MAX_THEME_ENTRIES:
        raise Bad(f'at most {MAX_THEME_ENTRIES} files in a theme pack')
    total = 0
    manifest = css = None
    seen, images = set(), set()
    for info in infos:
        n = info.filename
        if n.lower() in seen:
            raise Bad(f'duplicate theme entry: {n}')
        seen.add(n.lower())
        if n.startswith('/') or {'.', '..'}.intersection(n.split('/')) or ':' in n or '\\' in n:
            raise Bad(f'unsafe path in the theme: {n}')
        if n.endswith('/'):
            continue
        limit = MAX_THEME_FONT if n.startswith('fonts/') else MAX_THEME_ASSET
        if info.file_size > limit or info.flag_bits & 0x1:
            raise Bad(f'{n}: larger than {limit >> 20} MB or encrypted')
        total += info.file_size
        if total > 64 * 1024 * 1024:
            raise Bad('the theme unpacks to more than 64 MB')
        ext = os.path.splitext(n)[1].lower()
        if n == 'theme.json':
            if info.file_size > MAX_THEME_JSON:
                raise Bad('theme.json is larger than 256 KB')
            manifest = json.loads(z.read(n).decode('utf-8-sig'))
        elif n == 'styles.css':
            if info.file_size > MAX_THEME_JSON:
                raise Bad('styles.css is larger than 256 KB')
            css = z.read(info)
        elif n == 'styles.xaml':
            if info.file_size > MAX_THEME_XAML:
                raise Bad('styles.xaml is larger than 256 KB')
            bad = XAML_FORBIDDEN.search(z.read(n).decode('utf-8-sig', 'replace'))
            if bad:
                raise Bad(f'styles.xaml contains "{bad.group(0)}", which a theme may not use')
        elif n.startswith('assets/') and ext in THEME_IMAGES:
            images.add(n)
        elif n.startswith('fonts/') and n.count('/') == 1 and ext in THEME_FONTS:
            pass
        else:
            raise Bad(f'{n}: a theme may contain only theme.json, styles.xaml, styles.css (v3), images in assets/ and .ttf/.otf in fonts/')
    if manifest is None:
        raise Bad('the theme pack has no theme.json at its root')
    entry = check_theme_manifest(manifest, folder_id)
    if css is not None:
        if manifest['schemaVersion'] != 3:
            raise Bad('styles.css requires schemaVersion 3')
        check_theme_css(css, images)
    return entry


def themes():
    """(id, folder) for every theme folder."""
    return [(d.name, d) for d in sorted((ROOT / 'themes').glob('*/')) if d.is_dir()]


def theme_entry(tid, folder):
    """The index entry for themes/<id>/: <id>.nekotheme and an optional preview image."""
    files = {p.name for p in folder.iterdir() if p.is_file()}
    package = f'{tid}.nekotheme'
    if package not in files:
        raise Bad(f'themes/{tid}/ must contain {package}')
    previews = sorted(files & PREVIEW_IMAGES)
    extra = files - {package, 'README.md'} - PREVIEW_IMAGES
    if extra:
        raise Bad(f'themes/{tid}/: unexpected files {", ".join(sorted(extra))}')
    if len(previews) > 1:
        raise Bad(f'themes/{tid}/: only one preview image')
    data = (folder / package).read_bytes()
    _, name, author, version = read_theme(data, tid)
    base = f'https://raw.githubusercontent.com/{REPO}/main/themes/{tid}/'
    entry = {'type': 'theme', 'id': tid, 'name': name, 'author': author, 'version': version,
             'download': base + package, 'sha256': hashlib.sha256(data).hexdigest(), 'size': len(data)}
    if previews:
        pdata = (folder / previews[0]).read_bytes()
        if not 0 < len(pdata) <= MAX_PREVIEW:
            raise Bad(f'themes/{tid}/{previews[0]}: at most 2 MB')
        if not (pdata.startswith(b'\x89PNG') or pdata.startswith(b'\xff\xd8') or pdata[8:12] == b'WEBP'):
            raise Bad(f'themes/{tid}/{previews[0]}: not a PNG, JPEG or WebP image')
        entry['preview'] = base + previews[0]
    return entry


EXPERIMENT_SCHEMA = json.loads((ROOT / 'tools/nekoexp.schema.json').read_text(encoding='utf-8'))
MAX_EXPERIMENT = 32 * 1024


def unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise Bad(f'duplicate JSON key: {key!r}')
        result[key] = value
    return result


def check_experiment_fields(node, schema):
    if not isinstance(node, dict) or set(node) != set(schema['required']):
        raise Bad("expected exactly: " + ', '.join(schema['required']))
    for key, rule in schema['properties'].items():
        if rule.get('type') != 'string':
            continue
        text = node[key]
        if (not isinstance(text, str) or not text.strip()
                or len(text) > rule.get('maxLength', 48)
                or re.search(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ud800-\udfff]', text)
                or ('pattern' in rule and not re.fullmatch(rule['pattern'], text))):
            raise Bad(f'invalid experiment {key}')


def check_binding(key, value):
    rule = EXPERIMENT_SCHEMA['$defs']['bindings']['properties'].get(key)
    if rule is not None:
        if rule.get('type') == 'boolean' and type(value) is bool:
            return
        if type(value) is int:
            if 'enum' in rule and value in rule['enum']:
                return
            if rule.get('type') == 'integer' and rule['minimum'] <= value <= rule['maximum']:
                return
    raise Bad(f'unknown or invalid action: {key!r}')


def read_experiment(data, eid):
    if not 0 < len(data) <= MAX_EXPERIMENT:
        raise Bad('expected 1–32768 bytes')
    try:
        pack = json.loads(data.decode('utf-8'), object_pairs_hook=unique_object)
    except (ValueError, RecursionError) as exc:
        raise Bad('invalid UTF-8 JSON') from exc
    check_experiment_fields(pack, EXPERIMENT_SCHEMA)
    if pack['schema'] != 'nekoexp/1' or pack['id'] != eid or not VERSION.fullmatch(pack['version']):
        raise Bad('expected nekoexp/1, matching directory id and a dotted version')
    ids, features = pack['hardware'], pack['features']
    pattern = EXPERIMENT_SCHEMA['properties']['hardware']['items']['pattern']
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 64
            or not all(isinstance(h, str) and re.fullmatch(pattern, h) for h in ids)
            or len(set(ids)) != len(ids)):
        raise Bad('expected 1–64 distinct PCI or USB hardware ids')
    if not isinstance(features, list) or not 1 <= len(features) <= 16:
        raise Bad('expected 1–16 features')
    seen = set()
    for feature in features:
        check_experiment_fields(feature, EXPERIMENT_SCHEMA['properties']['features']['items'])
        if feature['id'] in seen:
            raise Bad('duplicate feature id')
        seen.add(feature['id'])
        on, off = feature['on'], feature['off']
        if not isinstance(on, dict) or not on or not isinstance(off, dict) or on.keys() != off.keys():
            raise Bad('on and off must address the same nonempty set of fields')
        for key, value in on.items():
            check_binding(key, value)
            check_binding(key, off[key])
            if value == off[key]:
                raise Bad(f'on and off are identical for {key!r}')
    return pack


def experiment_entries():
    root = ROOT / 'experiments'
    if not root.exists():
        return []
    entries = []
    for folder in sorted(root.iterdir()):
        eid = folder.name
        if folder.is_symlink() or not folder.is_dir() or not THEME_ID.fullmatch(eid):
            raise Bad(f'invalid experiment directory {eid!r}')
        package = folder / f'{eid}.nekoexp'
        for item in folder.iterdir():
            if item.is_symlink() or not item.is_file() or item.name not in {package.name, 'README.md'}:
                raise Bad(f'unexpected file in experiments/{eid}: {item.name!r}')
        if not package.is_file() or package.stat().st_size > MAX_EXPERIMENT:
            raise Bad(f'expected experiments/{eid}/{package.name} (at most 32 KiB)')
        data = package.read_bytes()
        try:
            p = read_experiment(data, eid)
        except Bad as exc:
            raise Bad(f'{eid}: {exc}') from exc
        ref = os.environ.get('GITHUB_SHA', 'main')
        entry = {k: p[k] for k in ('id', 'version', 'name', 'author', 'hardware')}
        entry.update(type='experiment', size=len(data), sha256=hashlib.sha256(data).hexdigest(),
                     download=f'https://raw.githubusercontent.com/{REPO}/{ref}/experiments/{eid}/{package.name}')
        entries.append(entry)
    if len(entries) > 128:
        raise Bad('at most 128 experiment packs per catalog')
    return entries


def cmd_validate():
    problems = []
    for mid, kind, path in sources():
        try:
            entry_for(mid, kind, path)
            print(f'ok  {mid} ({kind})')
        except (Bad, ValueError, OSError) as e:
            problems.append(f'{mid}: {e}')
    for tid, folder in themes():
        try:
            theme_entry(tid, folder)
            print(f'ok  {tid} (theme)')
        except (Bad, ValueError, OSError) as e:
            problems.append(f'theme {tid}: {e}')
    try:
        for entry in experiment_entries():
            print(f"ok  {entry['id']} (experiment)")
    except (Bad, OSError) as e:
        problems.append(f'experiments: {e}')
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
    listed = [theme_entry(tid, folder) for tid, folder in themes()]
    experiments = experiment_entries()
    index = {'format': 1, 'plugins': plugins, 'themes': listed, 'experiments': experiments}
    (out / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{len(plugins)} modules, {len(listed)} themes, {len(experiments)} experiments')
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
