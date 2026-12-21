import unittest

import store


class AncsTests(unittest.TestCase):
    def test_minimum_version_and_permissions(self):
        manifest = dict(api=3, id="com.example.alerts", version="1.0.0",
                        minNekodrop="3.5.9", name="Alerts", publisher="example",
                        kind="integration", category="tool",
                        entry=dict(type="exe", program="alerts.exe"),
                        permissions=["bluetooth", "ancs"])
        store.check_manifest(manifest)
        for patch in [dict(minNekodrop="3.5.8"), dict(permissions=["ancs"]),
                      dict(api=2, kind="transport")]:
            with self.subTest(patch=patch), self.assertRaises(store.Bad):
                store.check_manifest({**manifest, **patch})
