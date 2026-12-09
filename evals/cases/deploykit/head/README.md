# deploykit

Release-directory deployments for a single host: build an artifact from a source tree (or take
a prebuilt archive), put it into `releases/<id>` with a manifest, link shared paths, run the
target's command hooks, switch the `current` symlink atomically, health-check, roll back on
failure and prune old releases.

```
deploykit deploy web
deploykit deploy web --artifact dist/app-1.4.2.tar.gz --ref v1.4.2
deploykit deploy web --dry-run
deploykit status web
deploykit rollback web --steps 1
deploykit prune web --keep 3
```

Configuration: docs/config.md. Layout of a target: docs/layout.md. Plugins: docs/plugins.md.
Conventions for contributors: CONTRIBUTING.md.

Python 3.10+, standard library only.
