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
      "plugins": ["deploykit.contrib.freeze", "deploykit.contrib.revision"]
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

Every key except `root` and `source` may also be given in `defaults`.
