import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import store


class Experiments(unittest.TestCase):
    def setUp(self):
        self.eid = 'test-only'
        self.pack = {
            'schema': 'nekoexp/1', 'id': self.eid, 'version': '1.0.0',
            'author': 'Test', 'name': 'Fixture', 'hardware': [r'USB\VID_FFFF&PID_FFFF'],
            'features': [{'id': 'test', 'name': 'Test', 'hint': 'Test',
                          'on': {'pinChannel': 6}, 'off': {'pinChannel': 0}}],
        }
        self.raw = json.dumps(self.pack).encode()

    def test_empty_catalog(self):
        with tempfile.TemporaryDirectory() as d, patch.object(store, 'ROOT', Path(d)):
            self.assertEqual(store.experiment_entries(), [])
            (Path(d) / 'experiments').mkdir()
            self.assertEqual(store.experiment_entries(), [])

    def test_index(self):
        with tempfile.TemporaryDirectory() as d, patch.object(store, 'ROOT', Path(d)):
            folder = Path(d) / 'experiments' / self.eid
            folder.mkdir(parents=True)
            (folder / f'{self.eid}.nekoexp').write_bytes(self.raw)
            entry, = store.experiment_entries()
        self.assertEqual(entry['sha256'], hashlib.sha256(self.raw).hexdigest())
        self.assertTrue(entry['download'].endswith(f'/experiments/{self.eid}/{self.eid}.nekoexp'))
        self.assertEqual(entry['hardware'], self.pack['hardware'])
        self.assertEqual(entry['size'], len(self.raw))

    def test_actions_and_limits(self):
        rules = store.EXPERIMENT_SCHEMA['$defs']['bindings']['properties']
        self.assertEqual(len(rules), 31)
        for key, rule in rules.items():
            if rule.get('type') == 'integer':
                store.check_binding(key, rule['minimum'])
                store.check_binding(key, rule['maximum'])
                with self.assertRaises(store.Bad):
                    store.check_binding(key, rule['maximum'] + 1)
            elif 'enum' in rule:
                for n in rule['enum']:
                    store.check_binding(key, n)
            else:
                store.check_binding(key, False)
                store.check_binding(key, True)
        for key, v in [('highThroughput', 1), ('pinChannel', False), ('pinChannel', 36),
                       ('airdrop.fileRead', 0), ('airdrop.fileRead', 128.0), ('shell', True)]:
            with self.assertRaises(store.Bad):
                store.check_binding(key, v)

    def test_contract(self):
        for mut in [
                lambda p: p.update(schema='nekoexp/2'), lambda p: p.update(exe='x'),
                lambda p: p.update(hardware=['*']), lambda p: p.update(id='different'),
                lambda p: p.update(features=p['features'] * 2),
                lambda p: p['features'][0].update(off={}),
                lambda p: p['features'][0].update(on=p['features'][0]['off']),
                lambda p: p.update(name='a\nb')]:
            item = copy.deepcopy(self.pack)
            mut(item)
            with self.assertRaises(store.Bad):
                store.read_experiment(json.dumps(item).encode(), self.eid)
        for raw in [b'{"a":0,"a":1}', b'\xff', self.raw + b' ' * 32768]:
            with self.assertRaises(store.Bad):
                store.read_experiment(raw, self.eid)

    def test_one_file_per_directory(self):
        with tempfile.TemporaryDirectory() as d, patch.object(store, 'ROOT', Path(d)):
            folder = Path(d) / 'experiments' / self.eid
            folder.mkdir(parents=True)
            (folder / f'{self.eid}.nekoexp').write_bytes(self.raw)
            self.assertEqual(len(store.experiment_entries()), 1)
            (folder / 'unexpected').touch()
            with self.assertRaises(store.Bad):
                store.experiment_entries()
