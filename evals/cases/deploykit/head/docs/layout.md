# Target layout

```
<root>/
    releases/
        20261201093000/        a release: the artifact plus its manifest.json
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

## The release manifest

Every release has a `manifest.json` (see `deploykit/manifest.py`): id, target, created_at,
activated_at, user, ref, message, source (`source` or `archive:<file name>`), digest, files,
size and the step timings. A source deploy fills the release directory with
`releases.create_release()` (a rename of the staging directory); an archive deploy unpacks the
archive straight into `releases/<id>`. Either way the manifest is written right after.

Releases deployed by deploykit 2.4 and older have a `RELEASE` info file instead;
`releases.release_info()` reads either.

## Complete and incomplete releases

A release directory without its info is the leftover of an interrupted deploy.
`deploykit prune` removes such leftovers (`cleanup.remove_incomplete()`), except the live
release.

## The current symlink

`current` is a relative symlink replaced with `fsutil.atomic_symlink()`, so at any moment it
either points at the old release or at the new one.

## Rollback

`deploykit rollback` activates the release before the live one (or `--steps N` before, or
`--to ID`). A deploy whose health check fails is rolled back the same way, in the same process.
