"""Django-admin-like browser of every table, read-only (flip `can_edit` / `can_delete` on a view to allow writes)."""
from flask_admin import Admin
from sqlalchemy import Boolean, Date, DateTime, Integer, String, Time, inspect

from admin.i18n import lazy
from admin.views.base import ProtectedModelView, uid_cell
from db import db
from models import (
    BugReportModel, ChatMessageModel, GroupInvitationModel, GroupModel, GroupUser, ItemModel, PasswordResetToken,
    QuestionFeedbackModel, QuestionModel, QuestionVote, QuestionVoteTarget, ReportUserModel, SuggestionModel, UserBlockModel,
    UserModel, UserSecurity,
)

DATABASE_MODELS = [
    UserModel, UserSecurity, PasswordResetToken, GroupModel, GroupUser, GroupInvitationModel, ChatMessageModel,
    QuestionModel, QuestionVote, QuestionVoteTarget, QuestionFeedbackModel, ItemModel, SuggestionModel, BugReportModel,
    ReportUserModel, UserBlockModel,
]
# Secrets or credentials: never displayed, not even hashed.
SENSITIVE_COLUMNS = {'password', 'token_hash', 'auth_code', 'token'}
FILTERABLE_TYPES = (String, Integer, Boolean, DateTime, Date, Time)


def is_user_id(model, column) -> bool:
    """The users' primary key, or a foreign key to it (user_id, voterUser_id, reporter_id, blocked_id...)."""
    if model is UserModel and column.primary_key:
        return True
    return any(fk.target_fullname == 'users.id' for fk in column.foreign_keys)


def uid_formatter(key: str):
    return lambda v, c, m, n: uid_cell(getattr(m, key))


class ReadOnlyModelView(ProtectedModelView):
    can_create = False
    can_edit = False
    can_delete = False
    column_display_pk = True

    def __init__(self, model, *args, **kwargs):
        columns = [attr for attr in inspect(model).column_attrs if attr.key not in SENSITIVE_COLUMNS]
        # Every column, foreign keys included (Flask-Admin hides them by default).
        self.column_list = [attr.key for attr in columns]
        self.column_details_list = self.column_list
        self.column_searchable_list = [a.key for a in columns if isinstance(a.columns[0].type, String)]
        self.column_filters = [a.key for a in columns if isinstance(a.columns[0].type, FILTERABLE_TYPES)]
        # Every user ID shows the user popup on hover.
        self.column_formatters = {a.key: uid_formatter(a.key) for a in columns if is_user_id(model, a.columns[0])}
        self.column_formatters_detail = self.column_formatters
        super().__init__(model, *args, **kwargs)


def register_database_views(admin: Admin) -> None:
    for model in DATABASE_MODELS:
        table = model.__tablename__
        admin.add_view(ReadOnlyModelView(model, db.session, name=table, endpoint=f'db_{table}',
                                         url=f'/admin/db/{table}', category=lazy('Database')))
