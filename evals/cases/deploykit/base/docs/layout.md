# Target layout

```
<root>/
    releases/
        20261201093000/        a release: the artifact plus the RELEASE info file
        20261203141512/
    current -> releases/20261203141512
    shared/                    linked into every release (see "shared" in the config)
    logs/deploy.log            JSON lines event log
    .staging/stage-XXXX/       a release being assembled
    .deploy.lock               present while a deploy, rollback or prune runs
```

## Release ids

A release id is the UTC time its deploy started, `YYYYmmddHHMMSS`. Ids sort in age order; every
module that needs "the previous release" or "the oldest releases" relies on that and on
`releases.list_releases()` returning ids oldest first.

## Complete and incomplete releases

`releases.create_release()` moves the staging directory into `releases/` and then writes the
`RELEASE` info file (JSON: target, created_at, user, digest, files, size, id). A release
directory without `RELEASE` is the leftover of an interrupted deploy. `deploykit prune` removes
such leftovers (`cleanup.remove_incomplete()`), except the live release.

## The current symlink

`current` is a relative symlink replaced with `fsutil.atomic_symlink()`, so at any moment it
either points at the old release or at the new one.

## Rollback

`deploykit rollback` activates the release before the live one (or `--steps N` before, or
`--to ID`). A deploy whose health check fails is rolled back the same way, in the same process.
