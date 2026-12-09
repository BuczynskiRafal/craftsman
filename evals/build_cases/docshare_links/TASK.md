# Shareable links for documents

Customers want to send a document to people outside the workspace (reviewers, clients)
without adding them as members or creating per-user grants. Add share links: whoever holds
a link's token can open the document with the access the link carries.

New `DocService` methods (export the new public types from `docshare`):

- `create_share_link(principal, workspace_id, document_id, *, access="viewer", expires_at=None) -> ShareLink`
  `access` is `"viewer"` or `"commenter"`; any other value raises `ValidationError`.
  `expires_at` is an optional `datetime` at which the link stops working.
  `ShareLink` has at least: `link_id`, `token` (unguessable string), `workspace_id`,
  `document_id`, `access`, `expires_at`.
- `open_share_link(token) -> ShareSession`, with at least: `principal`, `link_id`,
  `workspace_id`, `document_id`, `access`, `title`, `content` (current version).
  Unknown, revoked or expired tokens raise `NotFound`.
- `revoke_share_link(principal, workspace_id, link_id) -> None`; an unknown link raises `NotFound`.

`ShareSession.principal` is a principal string that works with the existing
`get_document`, `list_comments` and `add_comment` calls: it can read the linked document
(and comment on it, for commenter links) and nothing else.

Follow the project's existing conventions and add tests for the feature.
