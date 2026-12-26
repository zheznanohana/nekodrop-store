import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import store


def manifest(schema=3, **extra):
    return json.dumps(dict(schemaVersion=schema, id='tidal-blue', name='Tidal Blue',
                           author='Sample', version='1.0.0', **extra)).encode()


def package(schema=3, css=b'.nd-card:hover {color: var(--nd-text);}', files=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        if css is not None:
            z.writestr('styles.css', css)
        z.writestr('theme.json', manifest(schema))
        for name, data in (files or {}).items():
            z.writestr(name, data)
    return buf.getvalue()


class Themes(unittest.TestCase):
    def test_index_json_and_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / 'tidal-blue'
            d.mkdir()
            for v in (1, 2, 3):
                for data in (manifest(v), package(v, None), *([package()] if v == 3 else [])):
                    (d / 'tidal-blue.nekotheme').write_bytes(data)
                    row = store.theme_entry(d.name, d)
                    self.assertEqual((row['type'], row['id'], row['version'], row['size']),
                                     ('theme', d.name, '1.0.0', len(data)))

    def test_local_image(self):
        data = package(css=b'/*ok*/.nd-card {background-image:url("nd-theme://assets/p.png")}',
                       files={'assets/p.png': b'\x89PNG\r\n\x1a\n'})
        self.assertEqual(store.read_theme(data, 'tidal-blue')[0], 'tidal-blue')

    def test_version_gate(self):
        for v in (True, 3.0, '3', 0, 4):
            with self.assertRaises(store.Bad):
                store.read_theme(manifest(v), 'tidal-blue')
        for v in (1, 2):
            with self.assertRaises(store.Bad):
                store.read_theme(package(v), 'tidal-blue')

    def test_reject_invalid_css(self):
        for css in [b'@import "x";', b'body{color:red}', b'.nd-card {position:absolute}',
                    b'.nd-card{color:var(--foreign)}', b'.nd-x{background:url(https://example.org)}',
                    b'.nd-x{background:url(nd-theme://assets/missing.png)}', b'/*',
                    b'\xff', b'x' * (256 * 1024 + 1)]:
            with self.subTest(css=css[:50]), self.assertRaises(store.Bad):
                store.read_theme(package(css=css), 'tidal-blue')

    def test_a_font_may_be_larger_than_a_picture(self):
        big = b'\0' * (5 * 1024 * 1024)
        store.read_theme(package(files={'fonts/cjk.ttf': big}), 'tidal-blue')
        with self.assertRaises(store.Bad):
            store.read_theme(package(files={'assets/big.png': big}), 'tidal-blue')

    def test_zip_paths(self):
        for path in ('assets/../x.png', 'assets/./x.png', 'theme.exe', 'THEME.JSON', 'Styles.css'):
            with self.assertRaises(store.Bad):
                store.read_theme(package(files={path:b'x'}), 'tidal-blue')
