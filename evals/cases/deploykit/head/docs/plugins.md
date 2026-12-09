# Plugins

A plugin is a module with a `register(registry)` function:

```python
def notify(target, layout, release, previous=None, **_):
    ...

def register(registry):
    registry.register("post_activate", notify)
```

Events, in deploy order: `pre_build`, `post_build`, `pre_activate`, `post_activate`, and
`post_rollback`. Callbacks receive keyword arguments: `target`, `layout`, `release`, `options`
(the deploy options: `dry_run`, `artifact`, `ref`, `message`), plus `artifact` (post_build) and
`previous` (post_activate, post_rollback). Always accept `**_` so new arguments do not break
your plugin.

The old names (`before_build`, `after_build`, `before_activate`, `after_activate`,
`after_rollback`) are still accepted by `register()`.

`post_build` is fired for source deploys only: an archive given with `deploy --artifact` was
built elsewhere, and its content is unpacked straight into the release directory.

A `pre_*` callback may stop the deploy by raising. Exceptions in the other events are reported
as warnings and do not fail the deploy. `pre_build` also runs for `deploy --dry-run`.

Built-in plugins: `deploykit.contrib.freeze` (refuse deploys while `shared/.deploy-freeze`
exists) and `deploykit.contrib.revision` (write a `REVISION` file into every release).
