"""Building the artifact of a release from the target's source tree."""

from dataclasses import dataclass

from . import shell
from .checksum import tree_digest
from .errors import ArtifactError
from .fsutil import copy_tree, tree_size
from .ignore import IgnoreRules


@dataclass(frozen=True)
class Artifact:
    """The content of a release before it is moved into releases/."""

    path: str
    digest: str
    files: int
    size: int

    def summary(self):
        return {"digest": self.digest, "files": self.files, "size": self.size}


def run_build(target, log=None):
    """Run the target's build command, if any, in its source directory."""
    if not target.build:
        return None
    if log is not None:
        log.append("build", command=shell.quote_for_log(target.build))
    return shell.run(target.build, cwd=target.source, env=target.env)


def collect(target, stage_dir):
    """Copy the deployable files of the source tree into ``stage_dir``."""
    rules = IgnoreRules(target.exclude)
    try:
        count = copy_tree(target.source, stage_dir, ignore=rules)
    except OSError as exc:
        raise ArtifactError(f"cannot copy {target.source}: {exc}") from exc
    if count == 0:
        raise ArtifactError(f"nothing to deploy in {target.source} (everything is excluded?)")
    return count


def build_artifact(target, stage_dir, log=None):
    """Build and collect the release content into ``stage_dir``; return its Artifact."""
    run_build(target, log)
    count = collect(target, stage_dir)
    return Artifact(stage_dir, tree_digest(stage_dir), count, tree_size(stage_dir))
