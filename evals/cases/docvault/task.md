# Multi-tenant workspaces

docvault has so far been one shared space for every account. This PR makes it multi-tenant: data
lives in **workspaces**, and users work in a workspace through a membership with a role.

- **Schema (migration 3).** New tables `workspaces` (slug, name, JSON settings) and `memberships`
  (workspace, user, role). `documents`, `tags`, `grants`, `attachments` and `audit_log` get a
  `workspace_id`. Existing data moves to a workspace `default`; existing users become its members
  (`owner` for installation admins, `editor` for everyone else).
- **Scoping.** Every repository function for workspace data takes `workspace_id` and only sees that
  workspace. Document slugs are now unique per workspace instead of globally. Workspace routes live
  under `/w/<workspace>/...`; the old `/docs`, `/search`, `/tags/popular` and `/attachments` routes
  are gone. Handlers start with `common.require_member(app, request, workspace, minimum_role)`; a
  workspace the caller is not a member of is reported as not found.
- **Roles.** `viewer`, `editor`, `admin`, `owner`. Editors create documents and upload; admins
  manage members and settings and have owner access to every document of the workspace; only
  owners manage owners, and the last owner cannot leave or be demoted. Viewers get at most `read`
  through grants. `permissions.granted_level` now folds the role in, so `access.py` keeps working
  unchanged.
- **Members API.** `GET/POST /w/<ws>/members`, `PATCH/DELETE /w/<ws>/members/<user_id>`; members can
  leave on their own. Removing a member also drops their grants in that workspace.
- **Workspace settings.** `GET/PATCH /w/<ws>/settings`: default visibility of new documents
  (private, or visible to the whole workspace), `allow_export`, `export_limit_mb`,
  `storage_limit_mb` (total attachment size of the workspace, checked on upload next to the
  per-user quota) and the default search sort and order. Settings are cached like roles.
- **Search** takes an `order` parameter (`asc`/`desc`); the workspace setting is the default.
- **Workspace export.** `POST /w/<ws>/export` writes all live attachments of the workspace into
  `<export_root>/workspace-<slug>/`, one folder per document named after its title, with the
  usual `manifest.json`. Exports respect `allow_export` and the smaller of the installation and
  workspace export limits.
- **Audit.** Entries record their workspace; workspace admins read theirs at `/w/<ws>/audit`,
  installation admins still read everything at `/audit`. `/me` lists the user's workspaces.
- Docs: `CONTRIBUTING.md` and `docs/access.md` describe the new rules. Tests are updated to the new
  routes and signatures, with new tests for isolation between workspaces, roles, members,
  settings and the workspace export.
