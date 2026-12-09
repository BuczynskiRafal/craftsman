# Command hooks, artifact archives, release manifests and `deploy --dry-run`

This PR adds the four things ops asked for before we move the remaining apps to deploykit.

**Command hooks per target.** Targets get a `hooks` section with `pre_deploy` and `post_deploy`
lists. A hook is a command line template, or an object with `command` and `timeout` (seconds,
default 300). Placeholders: `{release}`, `{release_path}`, `{target}`, `{ref}`, `{message}` and
`{user}`; `{{`/`}}` are literal braces. Unknown placeholders are rejected when the config is
loaded. `pre_deploy` hooks run in the new release directory after the shared links are made and
before activation; the first failure stops the deploy and the live release stays as it was.
`post_deploy` hooks run after activation and the health check; a failure is printed as a warning
and logged, the other hooks still run and the deploy succeeds. Hooks may use shell syntax
(pipes, redirections, `&&`) when they need it; those run through `/bin/sh -c` with the
placeholder values quoted for the shell (CONTRIBUTING.md now names this as the one exception to
"no shell"). Every command deploykit runs (build, hooks, health check) now also gets
`DEPLOYKIT_TARGET`, `DEPLOYKIT_USER`, `DEPLOYKIT_RELEASE`, `DEPLOYKIT_RELEASE_PATH` and
`DEPLOYKIT_REF`.

**Artifact archives.** `deploykit deploy --artifact FILE` deploys a prebuilt `.tar`, `.tar.gz`,
`.tgz` or `.zip` instead of building the source. The archive is unpacked straight into
`releases/<id>` (our biggest artifacts are several GB, so no extra copy through `.staging`). The
new target option `strip_components` drops leading directories such as `app-1.4.2/`. Links and
device files in archives are refused.

**Release manifest.** Every release gets a `manifest.json` (id, target, created/activated times,
user, `--ref`, `--message`, source, digest, file count, size, step timings). It supersedes the
`RELEASE` info file; releases deployed by 2.4 keep working and are shown with what their
`RELEASE` file knows. `releases` and `status` show where a release came from.

**`deploy --dry-run`.** `Deployer` is split into `plan()` and `execute(plan)` (`deploy()` still
does both); `--dry-run` prints the plan (release id, previous release, artifact, rendered hook
commands, releases a prune would remove) and stops.

Refactoring that comes with it: the deploy steps take a `DeployContext` (target, clock, log,
user, options) instead of separate arguments, and the plugin events are renamed to `pre_build`,
`post_build`, `pre_activate`, `post_activate` and `post_rollback` to match the command hooks;
`register()` still accepts the old names. Docs and tests are updated, version bumped to 2.5.0.
