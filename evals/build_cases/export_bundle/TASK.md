# Move projects between machines as a single bundle file

Users want to take a project from their laptop to another machine (or hand it to a
colleague) as one file and get the same project back on the other side. JSON exports
work, but they are huge for projects with many assets and cannot be opened with normal
tools. Add project bundles: a regular zip file containing the whole project.

API (new module `projkit/bundle.py`; re-export both functions from `projkit`):
- `export_bundle(project, dest_path) -> pathlib.Path` writes the bundle for `project`
  (a `Project`) to `dest_path` and returns the path written.
- `import_bundle(bundle_path, workspace) -> Project` creates a new project in `workspace`
  from a bundle and returns it. The new project gets a fresh id in that workspace and
  has the original's name, settings and files (notes and assets).
- A file that is not a valid bundle makes `import_bundle` raise `ProjkitError` (or a subclass).

Bundle layout: `manifest.json` at the root of the archive, describing the project and
listing its files as `"files": [{"path": "notes/day-1.md", ...}, ...]`, plus every
project file stored as `files/<path>` (e.g. `files/notes/day-1.md`, `files/assets/map.png`).

CLI:
- `python -m projkit export-bundle WORKSPACE PROJECT_ID DEST` prints the path written.
- `python -m projkit import-bundle WORKSPACE BUNDLE` prints the new project id.

Follow the project's existing conventions and add tests for the feature.
