"""Deploy history, rebuilt from the event log."""

from dataclasses import dataclass

from .clock import iso
from .formatting import human_duration, table

SLOW_DEPLOY_SECONDS = 600


@dataclass(frozen=True)
class DeployRecord:
    release: str
    at: float
    outcome: str
    duration: float = None
    user: str = ""
    detail: str = ""


def records(events):
    """DeployRecords for the deploy, deploy_failed and rollback events, oldest first."""
    found = []
    for event in events:
        kind = event.get("event")
        if kind == "deploy":
            found.append(
                DeployRecord(event.get("release", "?"), event["at"], "ok", event.get("duration"), event.get("user", ""))
            )
        elif kind == "deploy_failed":
            found.append(
                DeployRecord(
                    event.get("release", "?"),
                    event["at"],
                    "failed",
                    event.get("duration"),
                    event.get("user", ""),
                    event.get("error", ""),
                )
            )
        elif kind == "rollback":
            found.append(
                DeployRecord(event.get("release", "?"), event["at"], "rollback", None, "", f"from {event.get('previous')}")
            )
    return found


def summarize(recs):
    deploys = [r for r in recs if r.outcome in ("ok", "failed")]
    timed = [r.duration for r in deploys if r.duration is not None]
    return {
        "deploys": len(deploys),
        "failed": sum(1 for r in deploys if r.outcome == "failed"),
        "rollbacks": sum(1 for r in recs if r.outcome == "rollback"),
        "mean_duration": (sum(timed) / len(timed)) if timed else None,
        "slowest": max(timed) if timed else None,
    }


def slow_deploys(recs, threshold=SLOW_DEPLOY_SECONDS):
    """Successful deploys that took longer than ``threshold`` seconds."""
    return [r for r in recs if r.outcome == "ok" and r.duration is not None and r.duration > threshold]


def format_history(recs, limit=20):
    shown = recs[-limit:] if limit else recs
    rows = [
        (iso(r.at), r.release, r.outcome, human_duration(r.duration), r.user, r.detail[:60])
        for r in reversed(shown)
    ]
    summary = summarize(recs)
    lines = [table(rows, headers=("when", "release", "outcome", "took", "user", "detail"))] if rows else ["no deploys yet"]
    if summary["deploys"]:
        lines.append("")
        lines.append(
            f"{summary['deploys']} deploys, {summary['failed']} failed, {summary['rollbacks']} rollbacks, "
            f"mean {human_duration(summary['mean_duration'])}, slowest {human_duration(summary['slowest'])}"
        )
        slow = slow_deploys(recs)
        if slow:
            lines.append(f"{len(slow)} deploy(s) slower than {human_duration(SLOW_DEPLOY_SECONDS)}")
    return "\n".join(lines)
