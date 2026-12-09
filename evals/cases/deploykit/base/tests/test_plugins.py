import os
import sys
import types

from deploykit import plugins
from deploykit.contrib import freeze, revision
from deploykit.errors import ConfigError, HookError
from deploykit.hooks import HookRegistry

from .support import TargetFixture


class PluginTests(TargetFixture):
    def test_load_builtin_plugins(self):
        target = self.make_target(plugins=["deploykit.contrib.freeze", "deploykit.contrib.revision"])
        reg = plugins.registry_for(target)
        self.assertEqual(reg.callbacks("before_build"), ["freeze"])
        self.assertEqual(reg.callbacks("after_build"), ["revision"])

    def test_missing_module_or_register(self):
        with self.assertRaises(ConfigError):
            plugins.load_plugin("deploykit_no_such_plugin", HookRegistry())
        module = types.ModuleType("deploykit_test_empty_plugin")
        sys.modules[module.__name__] = module
        self.addCleanup(sys.modules.pop, module.__name__)
        with self.assertRaises(ConfigError):
            plugins.load_plugin(module.__name__, HookRegistry())

    def test_freeze_vetoes(self):
        layout = self.make_target().layout.ensure()
        reg = HookRegistry()
        freeze.register(reg)
        reg.fire("before_build", layout=layout, release="r")
        with open(freeze.freeze_path(layout), "w") as fh:
            fh.write("release week")
        with self.assertRaises(HookError) as ctx:
            reg.fire("before_build", layout=layout, release="r")
        self.assertIn("release week", str(ctx.exception))

    def test_revision_writes_file(self):
        stage = os.path.join(self.tmp, "stage")
        os.makedirs(stage)
        artifact = types.SimpleNamespace(path=stage, digest="abc")
        revision.write_revision(layout=None, release="20260101000000", artifact=artifact)
        self.assertEqual(self.read(stage, "REVISION"), "20260101000000 abc\n")
