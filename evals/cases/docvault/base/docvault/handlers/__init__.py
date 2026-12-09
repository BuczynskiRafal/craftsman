"""Request handlers.

A handler is ``handler(app, request, **path_params) -> response``. It authenticates with
:func:`docvault.handlers.common.require_user` (or ``require_admin``) before anything else, validates
its input with :mod:`docvault.validation`, checks document access with
:func:`docvault.handlers.common.load_document`, and records state changes in the audit log.
"""
