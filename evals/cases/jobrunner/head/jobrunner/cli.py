"""Command line interface: ``python -m jobrunner <command>``.

Exit codes: 0 success, 1 the run failed (a job failed, was skipped or cancelled), 2 bad usage or
configuration (any JobRunnerError, including a strict hook failure), 3 another run holds the lock.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Mapping, Sequence, TextIO

from jobrunner import fsutil, history, logutil, report
from jobrunner.clock import Clock
from jobrunner.config import Config, load_config, resolve_workers
from jobrunner.errors import ConfigError, JobRunnerError, LockedError
from jobrunner.hooks import HookManager
from jobrunner.notify import EventLog, ProgressPrinter
from jobrunner.plan import render_plan
from jobrunner.runner import Runner
from jobrunner.spec import load_jobfile
from jobrunner.store import ResultStore
from jobrunner.summary import RunSummary, exit_code

EXIT_OK, EXIT_FAILED, EXIT_ERROR, EXIT_LOCKED = 0, 1, 2, 3


def _workers_arg(text: str) -> int:
    """``--workers N``: a number of threads, 0 for one per CPU."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {text!r}") from None
    try:
        return resolve_workers(value)
    except ConfigError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jobrunner", description="Run jobs with dependencies, retries and history.")
    parser.add_argument("-f", "--jobfile", type=Path, help="jobfile (default: jobs.json or the configured one)")
    parser.add_argument("-c", "--config", type=Path, help="configuration file (default: ./jobrunner.json if present)")
    parser.add_argument("-v", "--verbose", action="count", default=0, help="log more (-v info, -vv debug)")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_selection(p: argparse.ArgumentParser) -> None:
        p.add_argument("names", nargs="*", help="jobs to run (default: all)")
        p.add_argument("-t", "--tag", action="append", default=[], help="also select jobs with this tag")
        p.add_argument("--only", action="store_true", help="do not add the dependencies of the selected jobs")
        p.add_argument("--resume", action="store_true", help="leave out jobs that succeeded last time")

    run = sub.add_parser("run", help="run jobs")
    add_selection(run)
    run.add_argument("--fail-fast", action="store_true", default=None, help="stop at the first failed job")
    run.add_argument("--strict-hooks", action="store_true", default=None, help="a failing hook aborts the run")
    run.add_argument("--output", type=Path, help="write the output of the run's last job to this file (JSON)")
    run.add_argument("--json", action="store_true", help="print the summary as JSON")
    run.add_argument("-q", "--quiet", action="store_true", help="no progress lines")
    run.add_argument(
        "-w", "--workers", type=_workers_arg, default=None,
        help="jobs to run at the same time (default: the configured number, 4; 0: one per CPU)",
    )

    plan = sub.add_parser("plan", help="show which jobs would run, in waves")
    add_selection(plan)

    sub.add_parser("list", help="list the jobs of the jobfile")
    sub.add_parser("status", help="last status of every job")

    hist = sub.add_parser("history", help="statistics of a job over the stored runs")
    hist.add_argument("name", nargs="?", help="job name")
    hist.add_argument("--limit", type=int, default=20, help="number of runs to look at (default 20)")
    hist.add_argument("--flaky", action="store_true", help="list flaky jobs instead")
    hist.add_argument("--export", type=Path, help="also write the results as JSON to this file")

    reset = sub.add_parser("reset", help="forget the state of jobs")
    reset.add_argument("names", nargs="*", help="jobs to forget (default: all)")

    show = sub.add_parser("show", help="show a stored run")
    show.add_argument("run_id", help="run id, or 'latest'")
    return parser


class App:
    """The state of one CLI invocation."""

    def __init__(self, args: argparse.Namespace, out: TextIO, err: TextIO, env: Mapping[str, str], cwd: Path, clock: Clock | None) -> None:
        self.args = args
        self.out = out
        self.err = err
        self.config = load_config(args.config, env, cwd)
        if args.jobfile is not None:
            self.config = self.config.with_overrides(jobfile=args.jobfile if args.jobfile.is_absolute() else cwd / args.jobfile)
        self.cwd = cwd
        self.clock = clock
        self._graph = None

    @property
    def graph(self):  # noqa: ANN201 - the Graph, loaded on first use
        if self._graph is None:
            self._graph = load_jobfile(self.config.jobfile)
        return self._graph

    def path(self, path: Path) -> Path:
        """``path`` relative to the working directory of the invocation."""
        return path if path.is_absolute() else self.cwd / path

    def print(self, text: str = "") -> None:
        self.out.write(text + "\n")

    def runner(self, config: Config | None = None) -> Runner:
        config = config or self.config
        hooks = HookManager(strict=config.strict_hooks)
        if self.args.command == "run" and not self.args.quiet and not self.args.json:
            ProgressPrinter(self.out).install(hooks)
        if config.event_log is not None:
            EventLog(config.event_log, self.clock or _system_clock()).install(hooks)
        return Runner(self.graph, config, clock=self.clock, hooks=hooks)

    # --- commands -----------------------------------------------------------------------------

    def cmd_run(self) -> int:
        a = self.args
        config = self.config.with_overrides(fail_fast=a.fail_fast, strict_hooks=a.strict_hooks, workers=a.workers)
        outcome = self.runner(config).run(a.names, a.tag, with_deps=not a.only, resume=a.resume, workers=config.workers)
        summary = outcome.summary
        if a.output is not None:
            fsutil.write_json(self.path(a.output), summary.output)
        if a.json:
            data = {"summary": summary.to_dict(), "metrics": outcome.metrics, "workers": outcome.workers}
            self.print(json.dumps(data, indent=2, sort_keys=True, default=str))
        else:
            if outcome.interrupted:
                self.print("previous run was interrupted while running: " + ", ".join(outcome.interrupted))
            if outcome.resumed:
                self.print("resumed, left out: " + ", ".join(outcome.resumed))
            self.print(report.render_run(summary, outcome.results))
            self.print(f"{summary.total} job(s) on {outcome.workers} worker(s)")
        return exit_code(summary)

    def cmd_plan(self) -> int:
        a = self.args
        waves = self.runner().plan(a.names, a.tag, with_deps=not a.only, resume=a.resume)
        self.print(render_plan(waves))
        return EXIT_OK

    def cmd_list(self) -> int:
        for job in self.graph.topological_order():
            line = job.describe()
            if job.description:
                line += f"  - {job.description}"
            self.print(line)
        return EXIT_OK

    def cmd_status(self) -> int:
        state = self.runner().load_state()
        if state.is_empty():
            self.print("no runs yet")
            return EXIT_OK
        if state.in_progress:
            self.print(f"run {state.last_run} is in progress or was interrupted")
        self.print(report.render_status(self.graph, state))
        return EXIT_OK

    def cmd_history(self) -> int:
        a = self.args
        store = ResultStore(self.config.store_dir)
        if a.flaky:
            stats = history.flaky_jobs(store, self.graph.names(), a.limit)
            for item in stats:
                self.print(f"{item.name}: {item.success_rate:.0%} of {item.runs} runs, {item.retried} retried")
            if not stats:
                self.print("no flaky jobs")
            return EXIT_OK
        if not a.name:
            raise JobRunnerError("history needs a job name or --flaky")
        rows = history.job_results(store, a.name, a.limit)
        for run_id, result in rows:
            self.print(f"{run_id}  {result.status.value:<9}  {result.attempts}  {result.duration:.1f}s")
        stats = history.job_stats(store, a.name, a.limit)
        self.print(f"{stats.runs} run(s), success rate {stats.success_rate:.0%}, mean {stats.mean_duration:.1f}s")
        if a.export is not None:
            fsutil.write_json(self.path(a.export), [dict(result.to_dict(), run_id=run_id) for run_id, result in rows])
        return EXIT_OK

    def cmd_reset(self) -> int:
        state = self.runner().load_state()
        forgotten = state.reset(self.args.names or None)
        state.save()
        self.print(f"forgot {len(forgotten)} job(s)")
        return EXIT_OK

    def cmd_show(self) -> int:
        store = ResultStore(self.config.store_dir)
        record = store.latest() if self.args.run_id == "latest" else store.load_run(self.args.run_id)
        if record is None:
            self.print("no runs yet")
            return EXIT_OK
        summary = RunSummary.from_dict(record.summary) if record.summary else None
        if summary is None:
            raise JobRunnerError(f"run {record.run_id} has no summary")
        self.print(report.render_run(summary, record.results))
        return EXIT_OK


def _system_clock() -> Clock:
    from jobrunner.clock import SystemClock

    return SystemClock()


def main(
    argv: Sequence[str] | None = None,
    out: TextIO | None = None,
    err: TextIO | None = None,
    env: Mapping[str, str] | None = None,
    cwd: Path | None = None,
    clock: Clock | None = None,
) -> int:
    out = out if out is not None else sys.stdout
    err = err if err is not None else sys.stderr
    args = build_parser().parse_args(argv)
    handler = logutil.configure(args.verbose, err) if args.verbose else None
    try:
        app = App(args, out, err, os.environ if env is None else env, Path(cwd) if cwd else Path.cwd(), clock)
        return getattr(app, "cmd_" + args.command)()
    except LockedError as exc:
        err.write(f"jobrunner: {exc}\n")
        return EXIT_LOCKED
    except JobRunnerError as exc:
        err.write(f"jobrunner: {exc}\n")
        return EXIT_ERROR
    finally:
        if handler is not None:
            logutil.unconfigure(handler)


def entry_point() -> None:  # pragma: no cover - console script
    sys.exit(main())
