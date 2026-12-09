"""deploykit: release-directory deployments for a single host.

A target is a directory on the deploy host laid out like this::

    <root>/
        releases/<release id>/   one directory per deployed release, with its manifest.json
        current -> releases/<id> symlink to the live release
        shared/                  files that survive releases (uploads, .env)
        logs/deploy.log          JSON lines event log
        .staging/                temporary build output, same filesystem as releases/
        .deploy.lock             held while a deploy, rollback or prune runs

See docs/layout.md for the full description and CONTRIBUTING.md for the conventions every
module follows.
"""

__version__ = "2.5.0"

__all__ = ["__version__"]
