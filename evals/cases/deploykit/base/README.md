# deploykit

Release-directory deployments for a single host: build an artifact from a source tree, move it
into `releases/<id>`, link shared paths, switch the `current` symlink atomically, health-check,
roll back on failure and prune old releases.

```
deploykit deploy web
deploykit status web
deploykit rollback web --steps 1
deploykit prune web --keep 3
```

Configuration: docs/config.md. Layout of a target: docs/layout.md. Plugins: docs/plugins.md.
Conventions for contributors: CONTRIBUTING.md.

Python 3.10+, standard library only.
