# Jobfile

A jobfile is a JSON object with a `jobs` list and optional `defaults`.

| key | meaning |
| --- | --- |
| `name` | lower case letters, digits, `_`, `.`, `-`; at most 64 characters |
| `call` | `module:function`, called with a `JobContext`; its return value is the job's output |
| `shell` | a command line, split like a shell would but never run through a shell; `{param}` placeholders are filled from `params` |
| `cwd` | working directory of a `shell` job, relative to the jobfile |
| `deps` | names of the jobs that must succeed first |
| `retry` | `{"attempts": 3, "delay": 2, "factor": 2, "max_delay": 60}`; delays in seconds |
| `timeout` | seconds; passed to the job (shell jobs are killed after it) |
| `tags` | list of strings, for `run --tag` |
| `priority` | higher runs first among jobs that are ready at the same time |
| `params` | object passed to the job as `ctx.params` |

`defaults` may hold `retry` and `timeout`, used by every job that does not set them.

The output of a run is the output of its last job; `jobrunner run --output FILE` writes it as
JSON.
