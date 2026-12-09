# Contributing

## Ground rules

- Python 3.10+, standard library only. No new dependencies.
- `python3 -m unittest` must stay green. Add tests next to the feature
  (`tests/test_<feature>.py`); shared fixtures live in `tests/support.py`.
- Public names are re-exported from `projkit/__init__.py` and listed in `__all__`.
- CLI commands live in `projkit/cli.py`, one `cmd_*` function each, and return
  an exit status instead of calling `sys.exit`.

## Checklist for code that reads or writes project data

1. **Paths**: every filesystem access driven by a project-relative path goes
   through `paths.confine(root, rel)`. Never build `root / rel` yourself.
2. **Writes**: every file we create goes through `atomic.atomic_write` or
   `atomic.atomic_writer`. A failure must leave the destination untouched.
3. **Bytes, not text**: copy and fingerprint files with `Project.read_bytes`.
   `read_text` / `Note.text` are the editor view (newlines normalized).
4. **Secrets**: anything leaving the machine carries
   `redact.redact_settings(project.settings)`, never the raw settings.
5. **Manifests**: artifacts carry a manifest from `manifest.build_manifest`;
   readers call `manifest.validate_manifest` first.
6. **Reproducibility**: artifacts are byte-identical for identical project
   state. Use `jsonio` for JSON; never embed the current time.
7. **Time**: only from the injected clock (`Workspace.clock`, `Project.clock`).
8. **Errors**: raise `ProjkitError` subclasses; wrap third-party exceptions.
9. **Imports build in staging**: `Workspace.begin_staging` / `commit_staged` /
   `abort_staging`, so a failed import leaves nothing behind.
10. **Audit**: workspace-level actions are recorded with `Workspace.audit`.

## Review focus

Exports and imports cross a trust boundary (another person's machine, a cloud
download), so reviewers look hardest at path handling, redaction and failure
cleanup in that code. See "Past incidents" in `docs/ARCHITECTURE.md`.
