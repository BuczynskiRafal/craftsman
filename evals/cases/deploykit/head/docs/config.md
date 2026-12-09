# Configuration (deploykit.json)

```json
{
  "defaults": {"keep_releases": 5, "env": {"APP_ENV": "production"}},
  "targets": {
    "web": {
      "root": "/srv/web",
      "source": ".",
      "build": ["make", "dist"],
      "exclude": ["*.pyc", "node_modules/", "/docs/build"],
      "shared": ["uploads", ".env"],
      "healthcheck": {"command": ["bin/check"], "retries": 2, "interval": 2, "timeout": 30},
      "plugins": ["deploykit.contrib.freeze", "deploykit.contrib.revision"],
      "hooks": {
        "pre_deploy": ["bin/migrate --release {release}", {"command": "bin/warm-cache", "timeout": 60}],
        "post_deploy": ["bin/notify --channel ops 'deployed {release} ({ref})' 2>&1 | logger -t deploykit"]
      },
      "strip_components": 1
    }
  }
}
```

| Key | Meaning |
| :-- | :-- |
| `root` | the target directory (see layout.md); relative to the config file |
| `source` | the directory the artifact is built from |
| `build` | an argument list run in `source` before collecting files |
| `exclude` | ignore patterns (see `deploykit/ignore.py`) |
| `keep_releases` | how many releases `prune` and every deploy keep (at least 1, default 5) |
| `shared` | relative paths linked from `shared/` into every release |
| `healthcheck` | argument list (or object with `command`, `retries`, `interval`, `timeout`) run in the new release after activation |
| `env` | extra environment variables for every command deploykit runs |
| `plugins` | modules with a `register(registry)` function, see plugins.md |
| `lock_stale_after` | seconds after which a lock is considered abandoned (default 3600) |
| `hooks` | command hooks: `pre_deploy` and `post_deploy` lists of command templates (or objects with `command` and `timeout` in seconds, default 300), see below |
| `strip_components` | leading path components dropped from every member of a `--artifact` archive (default 0) |

## Command hooks

A hook is a command line template run in the new release directory. Placeholders:
`{release}` (the release id), `{release_path}` (the release directory), `{target}`, `{ref}` and
`{message}` (from `deploy --ref/--message`) and `{user}`. Write `{{` and `}}` for literal braces.
A hook without shell syntax is split into words first and run without a shell, so every value
stays one argument. A hook that uses pipes, redirections, `&&`, `||` or `;` runs through
`/bin/sh -c`, with every value quoted for the shell.
Every command deploykit runs (build, hooks, health check) also gets the environment variables
`DEPLOYKIT_TARGET`, `DEPLOYKIT_USER`, `DEPLOYKIT_RELEASE`, `DEPLOYKIT_RELEASE_PATH` and
`DEPLOYKIT_REF` where they apply.

`pre_deploy` hooks run after the shared links are made and before the release goes live; the
first failure stops the deploy. `post_deploy` hooks run after activation and the health check;
failures are reported as warnings and logged, and the deploy still succeeds.

Every key except `root` and `source` may also be given in `defaults`.
