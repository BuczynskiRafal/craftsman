"""Deploy freeze: refuse to deploy while <root>/shared/.deploy-freeze exists.

The file may contain a reason, which is shown in the error. Rollbacks are not affected.
"""

import os

FREEZE_FILE = ".deploy-freeze"


def freeze_path(layout):
    return os.path.join(layout.shared_dir, FREEZE_FILE)


def check_freeze(layout, **_payload):
    path = freeze_path(layout)
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        reason = fh.read().strip() or "no reason given"
    raise RuntimeError(f"deploys are frozen: {reason}")


def register(registry):
    registry.register("before_build", check_freeze, name="freeze")
