"""Request handlers.

A handler is ``handler(app, request, **path_params) -> response``. Handlers of workspace data
(every path under ``/w/<workspace>/``) start with :func:`docvault.handlers.common.require_member`,
which authenticates the user and checks the membership and minimum role; account-level handlers
use :func:`docvault.handlers.common.require_user` (or ``require_admin``). Handlers validate their
input with :mod:`docvault.validation`, check document access with
:func:`docvault.handlers.common.load_document`, and record state changes in the audit log with
the workspace they happened in.
"""
