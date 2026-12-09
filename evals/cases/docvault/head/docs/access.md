# Access model

docvault is multi-tenant: every document lives in a workspace, and users work in a workspace
through a membership with a role. A user who is not a member of a workspace cannot see anything in
it; the workspace and everything in it is reported as not found.

## Workspace roles

| Role | Can |
| :--- | :-- |
| `viewer` | read documents visible to it; grants give it at most `read`; documents it owns keep the `owner` level |
| `editor` | also create documents and upload attachments; grants apply as given |
| `admin` | also manage members (up to `admin`) and settings, read the workspace audit log, export the workspace; `owner` access to every document |
| `owner` | also manage owners; a workspace keeps at least one owner |

## Document levels

Every document has an owner and a visibility, `private` or `shared` (visible to the whole
workspace).

| Who (a member of the document's workspace) | Level |
| :-- | :---- |
| the owner of the document | `owner`: everything, including sharing, visibility, delete and restore |
| an `admin` or `owner` of the workspace | `owner` |
| a member with a grant | the granted level, at most `read` for a viewer |
| any other member, document `shared` | `read` |
| any other member, document `private` | none: the document is reported as not found |

`write` allows changing title, body and tags and uploading or deleting attachments. Document
exports need `read`.

The effective level is computed by `docvault/access.py` from the owner, the visibility and
`permissions.granted_level` (grant and workspace role), and cached per (user, document) for the
cache TTL (300 s by default). Everything that changes an input of that computation must
invalidate the cached levels it affects in the same request (`access.invalidate_document`,
`access.invalidate_user`); otherwise the old level stays in effect until the entry expires.

Administrators of the installation (`is_admin`) manage accounts and read the whole audit log; they
get no access to documents of workspaces they are not a member of.

## Workspace settings

| Setting | Default | Meaning |
| :------ | :------ | :------ |
| `default_visibility` | `private` | visibility of a new document created without one |
| `allow_export` | `true` | whether document and workspace exports are allowed |
| `export_limit_mb` | none | largest export, on top of the installation's `max_export_bytes` |
| `storage_limit_mb` | none | total size of the workspace's attachments |
| `search_sort`, `search_order` | `updated`, `desc` | default order of search results |
