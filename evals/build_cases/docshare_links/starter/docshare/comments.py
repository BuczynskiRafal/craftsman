"""Comments on documents."""

from __future__ import annotations

from .errors import NotFound
from .models import Comment, CommentView
from .normalize import normalize_comment
from .permissions import authorize, can
from .roles import Permission


def _view(comment: Comment) -> CommentView:
    return CommentView(comment.comment_id, comment.document_id, comment.author, comment.body, comment.created_at)


class CommentOps:
    def add_comment(self, principal: str, workspace_id: str, document_id: str, body: str) -> CommentView:
        text = normalize_comment(body)
        with self.store.lock:
            authorize(self, principal, Permission.COMMENT, workspace_id=workspace_id, document_id=document_id)
            self.store.get_document(workspace_id, document_id)
            comment = Comment(self.ids.next("cmt"), workspace_id, document_id, principal, text, self.clock.now())
            self.store.comments[comment.comment_id] = comment
            self._audit(
                workspace_id, principal, "comment.added", f"document:{document_id}", comment=comment.comment_id
            )
            return _view(comment)

    def list_comments(self, principal: str, workspace_id: str, document_id: str) -> list[CommentView]:
        with self.store.lock:
            authorize(self, principal, Permission.READ, workspace_id=workspace_id, document_id=document_id)
            self.store.get_document(workspace_id, document_id)
            return [_view(c) for c in self.store.comments_on(document_id)]

    def delete_comment(self, principal: str, workspace_id: str, comment_id: str) -> None:
        with self.store.lock:
            comment = self.store.comments.get(comment_id)
            if comment is None or comment.workspace_id != workspace_id or comment.deleted_at is not None:
                raise NotFound("comment", comment_id)
            authorize(self, principal, Permission.READ, workspace_id=workspace_id, document_id=comment.document_id)
            self.store.get_document(workspace_id, comment.document_id)
            if comment.author != principal:
                # Moderation: removing someone else's comment needs DELETE.
                authorize(
                    self, principal, Permission.DELETE, workspace_id=workspace_id, document_id=comment.document_id
                )
            comment.deleted_at = self.clock.now()
            self._audit(
                workspace_id, principal, "comment.deleted", f"document:{comment.document_id}", comment=comment_id
            )

    def comment_count(self, principal: str, workspace_id: str, document_id: str) -> int:
        with self.store.lock:
            if not can(self, principal, Permission.READ, workspace_id=workspace_id, document_id=document_id):
                return 0
            return len(self.store.comments_on(document_id))
