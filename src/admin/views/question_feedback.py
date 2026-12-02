"""The "Question feedback" tab: statistics, every pool question's ratings, one question in detail, every opinion."""
from flask import abort, current_app, request, url_for
from flask_admin import BaseView, expose
from flask_admin.contrib.sqla.filters import FilterEqual

from admin import feedback_stats
from admin.auth import SecretProtectedMixin
from admin.i18n import lazy
from admin.views.base import ProtectedModelView, cell, user_cell
from models import QuestionModel
from utils import question_themes

QUESTION_SORTS = list(feedback_stats.SORTS)
RATED_CHOICES = ("rated", "unrated", "all")
PAGE_SIZE = 100


class QuestionFeedbackStatsView(SecretProtectedMixin, BaseView):
    """Likes / dislikes of the questions, from A to Z."""

    def _themes(self) -> list[tuple[str, str]]:
        return sorted(((theme_id, feedback_stats.theme_label(theme_id)) for theme_id in question_themes),
                      key=lambda item: item[1].lower())

    @expose('/')
    def index(self):
        return self.render('admin/feedback_stats.html', data=feedback_stats.overview())

    @expose('/questions/')
    def questions_view(self):
        args = request.args
        sort = args.get('sort') if args.get('sort') in QUESTION_SORTS else 'total'
        desc = args.get('order', 'desc') != 'asc'
        rated = args.get('rated') if args.get('rated') in RATED_CHOICES else 'rated'
        try:
            min_opinions = max(int(args.get('min', 1)), 1)
        except ValueError:
            min_opinions = 1
        filters = {'theme': args.get('theme') or None, 'qtype': args.get('type') or None,
                   'search': (args.get('q') or '').strip() or None}
        rows = feedback_stats.question_table(sort=sort, desc=desc, min_opinions=min_opinions, rated=rated, **filters)
        types = sorted({(q.get('type') or '?').upper() for q in feedback_stats.question_pool})
        pages = max((len(rows) + PAGE_SIZE - 1) // PAGE_SIZE, 1)
        page = min(max(args.get('page', 1, type=int), 1), pages)
        return self.render('admin/feedback_questions.html', rows=rows[(page - 1) * PAGE_SIZE:page * PAGE_SIZE],
                           count=len(rows), page=page, pages=pages, sort=sort, desc=desc, rated=rated,
                           min_opinions=min_opinions, themes=self._themes(), types=types, args=args, **filters)

    @expose('/question/<int:question_id>/')
    def question_view(self, question_id: int):
        detail = feedback_stats.question_detail(question_id)
        if not detail['exists']:
            abort(404)
        return self.render('admin/feedback_question.html', q=detail)


def question_cell(served: QuestionModel | None):
    if served is None:
        return ''
    return cell('question_link', served.question_id, feedback_stats.question_info(served.question_id)['text'])


class QuestionFeedbackListView(ProtectedModelView):
    """Every single opinion, filterable by user ID, group, theme, like / dislike and date."""
    can_create = False
    can_edit = False
    can_delete = False

    column_list = ['id', 'user', 'liked', 'question', 'question.theme', 'question.group', 'question.date', 'timestamp']
    column_details_list = column_list
    column_labels = {
        'id': 'ID', 'user': lazy('User'), 'liked': lazy('Opinion'), 'question': lazy('Question'),
        'question.theme': lazy('Theme'), 'question.group': lazy('Group'), 'question.date': lazy('Served on'),
        'timestamp': lazy('Rated on'), 'user_id': lazy('User ID'), 'question.question_id': lazy('Question #'),
        'question.group_id': lazy('Group ID'),
    }
    column_filters = ['liked', 'timestamp', 'user_id', 'question.question_id', 'question.theme', 'question.group_id']
    column_sortable_list = ['id', 'liked', 'timestamp', ('question.theme', 'question.theme'),
                            ('question.date', 'question.date'), ('user', 'user.username')]
    column_default_sort = ('timestamp', True)
    column_searchable_list = ['user.username', 'user.email', 'question.theme']
    column_formatters = {
        'user': lambda v, c, m, n: user_cell(m.user),
        'liked': lambda v, c, m, n: cell('opinion', m.liked),
        'question': lambda v, c, m, n: question_cell(m.question),
        'question.theme': lambda v, c, m, n: feedback_stats.theme_label(m.question.theme if m.question else None),
        'question.group': lambda v, c, m, n: cell('group_link', m.question.group if m.question else None),
        'question.date': lambda v, c, m, n: m.question.date.strftime('%Y-%m-%d') if m.question else '',
    }
    column_formatters_detail = column_formatters


def opinions_url(**equals) -> str:
    """URL of the opinion list filtered on `column == value` (user_id=..., question_id=... the pool question).

    Flask-Admin names its filter arguments by position (flt0_9=...): look the positions up instead of hard-coding them."""
    view = next(v for v in current_app.extensions['admin'][0]._views if getattr(v, 'endpoint', '') == 'question_feedback_list')
    args = {}
    for position, (column, value) in enumerate(equals.items()):
        index = next(i for i, f in enumerate(view._filters)
                     if isinstance(f, FilterEqual) and f.column.key == column)
        args[f'flt{position}_{view.get_filter_arg(index, view._filters[index])}'] = value
    return url_for('question_feedback_list.index_view', **args)
