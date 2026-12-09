import json
import os
import unittest

from deploykit import config
from deploykit.errors import ConfigError

from .support import TargetFixture


class ConfigTests(TargetFixture):
    def test_load_and_resolve_relative_paths(self):
        path = self.write_config({"web": {"root": "target", "source": "src"}})
        cfg = config.load(path)
        target = cfg.target("web")
        self.assertEqual(target.root, os.path.join(self.tmp, "target"))
        self.assertEqual(target.source, os.path.join(self.tmp, "src"))
        self.assertEqual(target.keep_releases, 5)

    def test_defaults_are_merged_and_env_combined(self):
        path = self.write_config(
            {"web": {"root": "t", "source": "s", "env": {"B": "2"}}, "api": {"root": "a", "source": "s"}},
            defaults={"keep_releases": 3, "env": {"A": "1"}},
        )
        cfg = config.load(path)
        self.assertEqual(cfg.target("web").env, {"A": "1", "B": "2"})
        self.assertEqual(cfg.target("api").keep_releases, 3)
        self.assertEqual(cfg.names(), ["api", "web"])

    def test_only_target_is_default(self):
        cfg = config.load(self.write_config({"web": {"root": "t", "source": "s"}}))
        self.assertEqual(cfg.target().name, "web")

    def test_ambiguous_target(self):
        cfg = config.load(self.write_config({"a": {"root": "t", "source": "s"}, "b": {"root": "u", "source": "s"}}))
        with self.assertRaises(ConfigError):
            cfg.target()
        with self.assertRaises(ConfigError):
            cfg.target("c")

    def test_errors(self):
        cases = [
            [],
            {"targets": {}},
            {"targets": {"web": {"source": "s"}}},
            {"targets": {"web": {"root": "t", "source": "s", "keep_releases": 0}}},
            {"targets": {"web": {"root": "t", "source": "s", "build": "make"}}},
            {"targets": {"web": {"root": "t", "source": "s", "shared": ["../x"]}}},
            {"targets": {"web": {"root": "t", "source": "s", "healthcheck": {"command": []}}}},
            {"defaults": {"rooot": 1}, "targets": {"web": {"root": "t", "source": "s"}}},
            {"targets": {"web": {"root": "t", "source": "s", "hooks": ["bin/x"]}}},
            {"targets": {"web": {"root": "t", "source": "s", "hooks": {"pre_build": ["bin/x"]}}}},
            {"targets": {"web": {"root": "t", "source": "s", "hooks": {"pre_deploy": ["bin/x {nope}"]}}}},
            {"targets": {"web": {"root": "t", "source": "s", "hooks": {"pre_deploy": ["bin/x 'unclosed"]}}}},
            {"targets": {"web": {"root": "t", "source": "s", "hooks": {"pre_deploy": [{"timeout": 3}]}}}},
            {"targets": {"web": {"root": "t", "source": "s", "strip_components": -1}}},
        ]
        for data in cases:
            with self.subTest(data=data), self.assertRaises(ConfigError):
                config.parse(data, os.path.join(self.tmp, "x.json"))

    def test_invalid_json_and_missing_file(self):
        path = os.path.join(self.tmp, "bad.json")
        with open(path, "w") as fh:
            fh.write("{")
        with self.assertRaises(ConfigError):
            config.load(path)
        with self.assertRaises(ConfigError):
            config.load(os.path.join(self.tmp, "missing.json"))

    def test_find_config(self):
        path = self.write_config({"web": {"root": "t", "source": "s"}})
        nested = os.path.join(self.tmp, "a", "b")
        os.makedirs(nested)
        self.assertEqual(config.find_config(nested, environ={}), path)
        self.assertEqual(config.find_config(nested, environ={"DEPLOYKIT_CONFIG": "/x.json"}), "/x.json")

    def test_hooks(self):
        cfg = config.parse(
            {
                "defaults": {"hooks": {"post_deploy": ["bin/notify {target} {release}"]}},
                "targets": {
                    "web": {
                        "root": "t",
                        "source": "s",
                        "hooks": {
                            "pre_deploy": ["bin/migrate --ref {ref}", {"command": "bin/warm", "timeout": 60}],
                        },
                    },
                    "api": {"root": "a", "source": "s"},
                },
            },
            os.path.join(self.tmp, "x.json"),
        )
        web = cfg.target("web")
        self.assertEqual([h.template for h in web.hook_commands("pre_deploy")], ["bin/migrate --ref {ref}", "bin/warm"])
        self.assertEqual(web.hook_commands("pre_deploy")[1].timeout, 60.0)
        self.assertEqual(web.hook_commands("pre_deploy")[0].timeout, 300.0)
        self.assertEqual(web.hook_commands("post_deploy"), ())
        api = cfg.target("api")
        self.assertEqual([h.template for h in api.hook_commands("post_deploy")], ["bin/notify {target} {release}"])
        self.assertIn("pre_deploy: bin/warm", web.describe())
        with self.assertRaises(ValueError):
            web.hook_commands("pre_build")

    def test_strip_components(self):
        cfg = config.parse(
            {"targets": {"web": {"root": "t", "source": "s", "strip_components": 1}}}, os.path.join(self.tmp, "x.json")
        )
        self.assertEqual(cfg.target("web").strip_components, 1)

    def test_healthcheck_forms(self):
        cfg = config.parse(
            {"targets": {"web": {"root": "t", "source": "s", "healthcheck": ["bin/check", "--quick"]}}},
            os.path.join(self.tmp, "x.json"),
        )
        hc = cfg.target("web").healthcheck
        self.assertEqual(hc.command, ("bin/check", "--quick"))
        self.assertEqual(hc.retries, 2)
        self.assertIn("health:", cfg.target("web").describe())
        json.dumps(hc.command)


if __name__ == "__main__":
    unittest.main()
