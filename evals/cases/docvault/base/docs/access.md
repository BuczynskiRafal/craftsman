# Access model

Every document has an owner and a visibility, `private` or `shared`.

| Who | Level |
| :-- | :---- |
| the owner | `owner`: everything, including sharing, visibility, delete and restore |
| a user with a grant | the granted level: `read` or `write` |
| anyone else, document `shared` | `read` |
| anyone else, document `private` | none: the document is reported as not found |

`write` allows changing title, body and tags and uploading or deleting attachments. Exports need
`read`.

The effective level is computed by `docvault/access.py` and cached per (user, document) for the
cache TTL (300 s by default). Everything that changes an input of that computation must
invalidate the cached levels it affects in the same request (`access.invalidate_document`,
`access.invalidate_user`); otherwise the old level stays in effect until the entry expires.

Administrators (`is_admin`) manage accounts and read the audit log; they get no access to other
users' documents.
