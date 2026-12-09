# projkit

Projects of Markdown notes and binary assets, stored as plain directories inside
a workspace. Python 3.10+, standard library only.

```python
from projkit import Workspace, export_json, import_json

ws = Workspace("~/projkit")
project = ws.create_project("Field notes", settings={"theme": "dark"})
project.write_note("day-1.md", "# Day 1\n\nArrived.\n")
project.add_asset("map.png", png_bytes)

export_json(project, "field-notes.json")
copy = import_json(Workspace("/mnt/other"), "field-notes.json")
```

## Command line

```
python -m projkit create WORKSPACE NAME
python -m projkit list WORKSPACE
python -m projkit add-note WORKSPACE PROJECT_ID NAME FILE
python -m projkit export-json WORKSPACE PROJECT_ID DEST
python -m projkit export-md WORKSPACE PROJECT_ID DEST
python -m projkit import-json WORKSPACE SOURCE
python -m projkit search WORKSPACE PROJECT_ID QUERY
python -m projkit doctor WORKSPACE PROJECT_ID
python -m projkit verify ARTIFACT
```

## Development

```
python3 -m unittest
```

See `CONTRIBUTING.md` and `docs/ARCHITECTURE.md`.
