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
"Download project" as a bundle (a zip archive, see `verify.py` for the layout);
`projkit verify` accepts both.

Rules for every artifact writer:

- content from `Project.read_bytes`, so CRLF files, BOMs and binary assets
  round-trip byte for byte;
- settings redacted with `redact.redact_settings`;
- a manifest built with `manifest.build_manifest`, carrying
  `manifest.SCHEMA_VERSION`; that version is how a reader decides whether it
  can understand the artifact at all;
- reproducible output: the same project state gives the same bytes. JSON via
  `jsonio`; archives list members sorted by path and use a fixed timestamp
  (1980-01-01 00:00:00, the zip epoch) and fixed permissions instead of file
  mtimes or the current time;
- written with `atomic.atomic_write` / `atomic_writer`.

Rules for every artifact reader: validate the manifest first, confine every
path, verify sizes and hashes, build in staging, strip redaction placeholders.

## Past incidents

- **2.1.3**: `export_json` briefly used `Note.text`; Windows users' notes came
  back with LF line endings and every file showed up as modified in their git
  checkouts. Exporters now read bytes.
- **2.2.0**: a support dump included raw settings with a customer's sync token.
  Since then, anything leaving the machine goes through `redact.py`.
- **2.3.1**: an interrupted export truncated the user's previous export of the
  same project at the same path. All writers now go through `atomic.py`.
