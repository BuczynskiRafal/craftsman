# Plugins

A plugin is a module with a `register(registry)` function:

```python
def notify(target, layout, release, previous=None, **_):
    ...

def register(registry):
    registry.register("after_activate", notify)
```

Events, in deploy order: `before_build`, `after_build`, `before_activate`, `after_activate`, and
`after_rollback`. Callbacks receive keyword arguments: `target`, `layout`, `release`, plus
`artifact` (after_build) and `previous` (after_activate, after_rollback). Always accept `**_` so
new arguments do not break your plugin.

A `before_*` callback may stop the deploy by raising. Exceptions in the other events are reported
as warnings and do not fail the deploy.

Built-in plugins: `deploykit.contrib.freeze` (refuse deploys while `shared/.deploy-freeze`
exists) and `deploykit.contrib.revision` (write a `REVISION` file into every release).
