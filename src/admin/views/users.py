from flask import abort, flash, redirect, render_template, request, url_for
from flask_admin import expose
from flask_admin.actions import action
from lite_logging.lite_logging import log

from admin import stats
from admin.auth import safe_next_url
from admin.i18n import lazy, tr
from admin.views.base import CsrfOnlyForm, ProtectedModelView, cell, current_url, parse_user_id, uid_cell
from db import db
from models import UserModel


def set_user_disabled(user: UserModel, disabled: bool) -> None:
    """(De)activate an account. `deleted` is the soft-delete flag the API already enforces on every request;
    bumping session_version also invalidates every open session (like auth.set_session_version)."""
    user.deleted = disabled
    user.session_version = (user.session_version or 0) + 1
    log(f"Admin {'disabled' if disabled else 'reactivated'} user {user.id} ({user.username})", level="INFO")


class UserAdminView(ProtectedModelView):
    can_create = False
    can_edit = False
    can_delete = False  # accounts are only ever deactivated

    column_list = ['profile_picture', 'id', 'username', 'email', 'language', 'date_created', 'group_count', 'deleted']
    column_details_list = ['profile_picture', 'id', 'username', 'email', 'language', 'date_created', 'group_count',
                           'session_version', 'deleted']
    column_labels = {
        'profile_picture': '', 'id': 'ID', 'username': lazy('Username'), 'email': lazy('Email'),
        'language': lazy('Language'), 'date_created': lazy('Signed up'), 'group_count': lazy('Groups'),
        'deleted': lazy('Status'), 'session_version': lazy('Session version'),
    }
    column_searchable_list = ['username', 'email']  # and the exact ID: see _apply_search
    column_filters = ['deleted', 'language', 'date_created']
    column_sortable_list = ['id', 'username', 'email', 'language', 'date_created', 'deleted']
    column_default_sort = ('date_created', True)
    column_formatters_detail = {
        'profile_picture': lambda v, c, m, n: cell('avatar', m, 'md'),
        'id': lambda v, c, m, n: uid_cell(m.id),
        'group_count': lambda v, c, m, n: m.groups.count(),
        'deleted': lambda v, c, m, n: cell('user_status', m, CsrfOnlyForm().csrf_token, current_url()),
    }
    column_formatters = {
        'id': lambda v, c, m, n: uid_cell(m.id),
        'profile_picture': lambda v, c, m, n: cell('avatar', m),
        'group_count': lambda v, c, m, n: m.groups.count(),
        'deleted': lambda v, c, m, n: cell('user_status', m, CsrfOnlyForm().csrf_token, current_url()),
    }

    def search_placeholder(self) -> str:
        return tr('ID, username or email')

    def _apply_search(self, query, count_query, joins, count_joins, search):
        """A number (optionally #123) is an exact user ID; anything else is the usual text search."""
        user_id = parse_user_id(search)
        if user_id is not None:
            query = query.filter(UserModel.id == user_id)
            if count_query is not None:
                count_query = count_query.filter(UserModel.id == user_id)
            return query, count_query, joins, count_joins
        return super()._apply_search(query, count_query, joins, count_joins, search)

    @expose('/card/<int:user_id>/')
    def card_view(self, user_id: int):
        """HTML fragment of the user popup (static/admin.js)."""
        card = stats.user_card(user_id)
        return render_template('admin/_user_card.html', card=card, user_id=user_id), 200 if card else 404

    @expose('/find/')
    def find_view(self):
        """Navbar search: go to the user with this ID."""
        user_id = parse_user_id(request.args.get('id', ''))
        if user_id is not None and db.session.get(UserModel, user_id) is not None:
            return redirect(url_for('.details_view', id=user_id))
        flash(tr('No user with the ID #{id}.', id=request.args.get('id', '').strip()[:40]), 'error')
        return redirect(url_for('.index_view'))

    @expose('/toggle/<int:user_id>/', methods=['POST'])
    def toggle_view(self, user_id: int):
        back = safe_next_url(request.form.get('url'))
        if not CsrfOnlyForm(request.form).validate():
            flash(tr("Invalid CSRF token, reload the page."), 'error')
            return redirect(back)
        user = db.session.get(UserModel, user_id)
        if user is None:
            abort(404)
        set_user_disabled(user, not user.deleted)
        db.session.commit()
        message = "{username}'s account disabled." if user.deleted else "{username}'s account reactivated."
        flash(tr(message, username=user.username), 'success')
        return redirect(back)

    def _set_disabled(self, ids: list[str], disabled: bool) -> None:
        users = UserModel.query.filter(UserModel.id.in_([int(i) for i in ids])).all()
        for user in users:
            set_user_disabled(user, disabled)
        db.session.commit()
        message = "{count} account(s) disabled." if disabled else "{count} account(s) reactivated."
        flash(tr(message, count=len(users)), 'success')

    @action('disable', lazy('Disable'), lazy('Disable the selected accounts?'))
    def action_disable(self, ids):
        self._set_disabled(ids, True)

    @action('enable', lazy('Reactivate'), lazy('Reactivate the selected accounts?'))
    def action_enable(self, ids):
        self._set_disabled(ids, False)
