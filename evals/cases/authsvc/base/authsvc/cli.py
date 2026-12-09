"""Admin command line: ``python -m authsvc.cli --db auth.sqlite3 --as alice <command> ...``.

``--as`` names the administrator the command acts as; its permissions are checked like any other
caller's. ``init`` and ``create-user --bootstrap`` are the only commands that work without it, and
only while the database has no administrator yet.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import IO, Mapping, Sequence

from . import cleanup, export, importer, reports
from .admin import AdminService
from .clock import Clock, parse_duration, parse_user_time, to_iso
from .config import Settings
from .errors import AuthError, Conflict, NotFound, ValidationError
from .service import AuthService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="authsvc", description="Administer an authsvc database.")
    parser.add_argument("--db", required=True, help="path of the sqlite database")
    parser.add_argument("--as", dest="actor", help="user name of the administrator running the command")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="create or upgrade the database schema")

    p = sub.add_parser("create-user", help="create a user")
    p.add_argument("username")
    p.add_argument("email")
    p.add_argument("--password", help="initial password (default: read from AUTHSVC_PASSWORD)")
    p.add_argument("--role", default="user")
    p.add_argument("--bootstrap", action="store_true", help="create the first administrator")

    for name in ("grant", "revoke-role"):
        p = sub.add_parser(name, help=f"{'grant' if name == 'grant' else 'take away'} a role")
        p.add_argument("username")
        p.add_argument("role")

    for name in ("disable", "enable", "logout-user", "reset-password"):
        p = sub.add_parser(name)
        p.add_argument("username")

    p = sub.add_parser("users", help="list users")
    p.add_argument("--search", default="")
    p.add_argument("--sort", default="username", choices=["username", "-username", "created", "-created", "id", "-id"])
    p.add_argument("--limit", type=int)
    p.add_argument("--offset", type=int)

    p = sub.add_parser("sessions", help="list the sessions of a user")
    p.add_argument("username")
    p.add_argument("--all", action="store_true", help="include ended sessions")

    p = sub.add_parser("create-token", help="create an API token for a user")
    p.add_argument("username")
    p.add_argument("name")
    p.add_argument("--ttl", help="lifetime, e.g. 30d (default: the configured API token lifetime)")

    p = sub.add_parser("tokens", help="list API tokens")
    p.add_argument("--user")

    p = sub.add_parser("revoke-token", help="revoke an API token by id")
    p.add_argument("token_id", type=int)

    sub.add_parser("export-tokens", help="write the live API tokens as CSV (for compliance requests)")

    sub.add_parser("purge", help="delete ended sessions and tokens")

    p = sub.add_parser("import-sessions", help="import sessions from a legacy portal CSV")
    p.add_argument("csv_path")

    p = sub.add_parser("audit", help="show audit log entries")
    p.add_argument("--event")
    p.add_argument("--since", help="YYYY-MM-DD or ISO time, UTC")
    p.add_argument("--limit", type=int, default=50)

    sub.add_parser("report", help="print the weekly security summary")
    return parser


class Cli:
    def __init__(self, service: AuthService, out: IO[str], as_json: bool, environ: Mapping[str, str]) -> None:
        self.service = service
        self.admin = AdminService(service)
        self.out = out
        self.as_json = as_json
        self.environ = environ

    def emit(self, payload: object, text: str | None = None) -> None:
        if self.as_json or text is None:
            self.out.write(json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n")
        else:
            self.out.write(text + ("\n" if text and not text.endswith("\n") else ""))

    def user_id(self, username: str) -> int:
        user = self.service.users.find_by_username(username)
        if user is None:
            raise NotFound(f"no user {username!r}")
        return user.id

    def actor_id(self, args: argparse.Namespace) -> int:
        if not args.actor:
            raise ValidationError("this command needs --as ADMIN")
        return self.user_id(args.actor)

    def run(self, args: argparse.Namespace) -> int:
        handler = getattr(self, "cmd_" + args.command.replace("-", "_"))
        return int(handler(args) or 0)

    def cmd_init(self, args: argparse.Namespace) -> int:
        self.emit({"ok": True}, "database is up to date")
        return 0

    def cmd_create_user(self, args: argparse.Namespace) -> int:
        password = args.password or self.environ.get("AUTHSVC_PASSWORD", "")
        if args.bootstrap:
            if self.service.roles.count_with_role("admin"):
                raise ValidationError("there is already an administrator; use --as")
            user = self.service.register(args.username, args.email, password, role="admin")
        else:
            actor = self.actor_id(args)
            self.service.require(actor, "users:write")
            user = self.service.register(args.username, args.email, password, role=args.role, actor_id=actor)
        self.emit(user.public(), f"created user {user.username} (id {user.id})")
        return 0

    def cmd_grant(self, args: argparse.Namespace) -> int:
        done = self.admin.grant_role(self.actor_id(args), self.user_id(args.username), args.role)
        self.emit({"changed": done}, f"{args.username}: {'granted' if done else 'already has'} {args.role}")
        return 0

    def cmd_revoke_role(self, args: argparse.Namespace) -> int:
        done = self.admin.revoke_role(self.actor_id(args), self.user_id(args.username), args.role)
        self.emit({"changed": done}, f"{args.username}: {'removed' if done else 'does not have'} {args.role}")
        return 0

    def cmd_disable(self, args: argparse.Namespace) -> int:
        ended = self.admin.disable_user(self.actor_id(args), self.user_id(args.username))
        self.emit(ended, f"disabled {args.username}: " + ", ".join(f"{v} {k}" for k, v in ended.items()))
        return 0

    def cmd_enable(self, args: argparse.Namespace) -> int:
        self.admin.enable_user(self.actor_id(args), self.user_id(args.username))
        self.emit({"ok": True}, f"enabled {args.username}")
        return 0

    def cmd_logout_user(self, args: argparse.Namespace) -> int:
        ended = self.admin.force_logout(self.actor_id(args), self.user_id(args.username))
        self.emit({"sessions": ended}, f"ended {ended} session(s) of {args.username}")
        return 0

    def cmd_reset_password(self, args: argparse.Namespace) -> int:
        password = self.admin.reset_password(self.actor_id(args), self.user_id(args.username))
        self.emit({"password": password}, f"temporary password for {args.username}: {password}")
        return 0

    def cmd_users(self, args: argparse.Namespace) -> int:
        page = self.admin.list_users(self.actor_id(args), args.search, sort=args.sort, limit=args.limit,
                                     offset=args.offset)
        lines = [f"{u.id:>5}  {u.username:<24} {u.email:<32} {'disabled' if u.disabled else ''}" for u in page.items]
        lines.append(f"{len(page.items)} of {page.total}")
        self.emit({"total": page.total, "users": [u.public() for u in page.items]}, "\n".join(lines))
        return 0

    def cmd_sessions(self, args: argparse.Namespace) -> int:
        sessions = self.admin.user_sessions(self.actor_id(args), self.user_id(args.username), include_inactive=args.all)
        rows = [
            {"id": s.id, "created_at": to_iso(s.created_at), "last_seen_at": to_iso(s.last_seen_at),
             "expires_at": to_iso(s.expires_at), "ip": s.ip, "revoked": s.revoked_at is not None}
            for s in sessions
        ]
        lines = [f"{r['id']:>6}  {r['ip']:<16} seen {r['last_seen_at']}  expires {r['expires_at']}"
                 f"{'  revoked' if r['revoked'] else ''}" for r in rows]
        self.emit(rows, "\n".join(lines) or "no sessions")
        return 0

    def cmd_create_token(self, args: argparse.Namespace) -> int:
        actor = self.actor_id(args)
        owner = self.user_id(args.username)
        if owner != actor:
            self.service.require(actor, "users:write")
        ttl = parse_duration(args.ttl) if args.ttl else None
        token, record = self.service.create_api_token(owner, args.name, ttl=ttl)
        self.emit({"id": record.id, "token": token, "expires_at": to_iso(record.expires_at)},
                  f"token {record.id} for {args.username}: {token}\n(shown once; expires {to_iso(record.expires_at)})")
        return 0

    def cmd_tokens(self, args: argparse.Namespace) -> int:
        user_id = self.user_id(args.user) if args.user else None
        rows = self.admin.api_tokens(self.actor_id(args), user_id)
        lines = [f"{r['id']:>5}  user {r['user_id']:<5} {r['name']:<24} expires {r['expires_at']}" for r in rows]
        self.emit(rows, "\n".join(lines) or "no tokens")
        return 0

    def cmd_export_tokens(self, args: argparse.Namespace) -> int:
        export.write_api_tokens_csv(self.admin.api_tokens(self.actor_id(args)), self.out)
        return 0

    def cmd_revoke_token(self, args: argparse.Namespace) -> int:
        done = self.service.revoke_api_token(self.actor_id(args), args.token_id)
        self.emit({"changed": done}, f"token {args.token_id} {'revoked' if done else 'was already revoked'}")
        return 0

    def cmd_purge(self, args: argparse.Namespace) -> int:
        counts = cleanup.purge(self.service.db, self.service.clock, self.service.settings)
        self.emit(counts, ", ".join(f"{v} {k}" for k, v in counts.items()))
        return 0

    def cmd_import_sessions(self, args: argparse.Namespace) -> int:
        self.service.require(self.actor_id(args), "sessions:revoke")
        with open(args.csv_path, encoding="utf-8", newline="") as stream:
            result = importer.import_csv(self.service, stream)
        payload = {"imported": len(result.tokens), "expired": len(result.expired),
                   "unknown_users": len(result.unknown_users), "errors": result.errors, "tokens": result.tokens}
        self.emit(payload, json.dumps(payload, indent=2, sort_keys=True))
        return 1 if result.errors else 0

    def cmd_audit(self, args: argparse.Namespace) -> int:
        since = parse_user_time(args.since) if args.since else None
        entries = self.admin.audit_entries(self.actor_id(args), event=args.event, since=since, limit=args.limit)
        rows = [{"at": to_iso(e.at), "event": e.event, "actor_id": e.actor_id, "subject_id": e.subject_id,
                 "ip": e.ip, "detail": e.detail} for e in entries]
        lines = [f"{r['at']}  {r['event']:<22} actor={r['actor_id']} subject={r['subject_id']} {r['ip']}" for r in rows]
        self.emit(rows, "\n".join(lines) or "no entries")
        return 0

    def cmd_report(self, args: argparse.Namespace) -> int:
        self.service.require(self.actor_id(args), "audit:read")
        svc = self.service
        summary = reports.weekly_summary(svc.audit, svc.roles, svc.api_tokens, svc.clock)
        self.emit(summary, json.dumps(summary, indent=2, sort_keys=True))
        return 0


def main(
    argv: Sequence[str] | None = None, *, out: IO[str] | None = None, err: IO[str] | None = None,
    environ: Mapping[str, str] | None = None, clock: Clock | None = None,
) -> int:
    out = out or sys.stdout
    err = err or sys.stderr
    environ = os.environ if environ is None else environ
    args = build_parser().parse_args(argv)
    try:
        settings = Settings.from_mapping(environ)
        service = AuthService.open(args.db, settings, clock)
    except ValidationError as exc:
        err.write(f"error: {exc}\n")
        return 2
    try:
        return Cli(service, out, args.json, environ).run(args)
    except (AuthError, NotFound, Conflict, ValidationError) as exc:
        err.write(f"error: {exc}\n")
        return 2
    finally:
        service.db.close()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
