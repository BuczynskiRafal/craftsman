# Architecture

## Modules

| Module | Role |
| --- | --- |
| `workspace.py` | A directory of projects; creation, listing, staging, audit log. |
| `project.py` | One project directory: settings, notes, assets. |
| `paths.py` | Relative-path normalization and confinement (`confine`). |
| `atomic.py` | Atomic writes (`atomic_write`, `atomic_writer`). |
| `jsonio.py` | Canonical, reproducible JSON. |
| `redact.py` | Secret redaction for settings. |
| `manifest.py` | Project documents, artifact manifests, schema version. |
| `exporters.py` / `importer.py` | JSON export/import, Markdown rendering. |
| `verify.py` | Offline checks of artifacts (JSON exports and bundles). |
| `locks.py`, `audit.py`, `clock.py`, `ids.py`, `normalize.py` | Shared helpers. |
| `search.py`, `doctor.py`, `cli.py` | Features on top. |

## Paths

Paths inside projects are relative, POSIX, NFC-normalized and confined to the
project root. `paths.confine` resolves symlinks before checking, so a symlink
that leaves the project is treated like `../`. Paths that come from an artifact
are hostile input: an export can be produced by anyone.

## Artifacts

An *artifact* is anything that moves a project to another machine. Today:
JSON exports (`export_json` / `import_json`). Projkit cloud also offers
"Download project" as a bundle (a zip archive; `verify.py` documents and checks
the layout); `projkit verify` accepts both.

## Past incidents

- **2.1.3**: `export_json` briefly used `Note.text`; Windows users' notes came
  back with LF line endings and every file showed up as modified in their git
  checkouts.
- **2.2.0**: a support dump included raw settings with a customer's sync token.
- **2.3.1**: an interrupted export truncated the user's previous export of the
  same project at the same path.
