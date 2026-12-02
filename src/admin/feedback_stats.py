"""Question feedback (likes / dislikes) statistics for the admin "Question feedback" tab. Needs an app context.

Vocabulary:
- a *pool question* is an entry of data/questions.json (its `question_id`);
- a *served question* is a row of `questions`: one pool question asked to one group on one day;
- an *opinion* is a row of `question_feedback`: one like / dislike of a served question by one member,
  only possible after voting, so `votes` is the number of people who could give an opinion.
"""
import datetime
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from sqlalchemy import func

from admin.i18n import get_locale
from db import db
from models import GroupModel, QuestionFeedbackModel, QuestionModel, QuestionVote, UserModel
from utils import question_pool, question_themes

# Below this many opinions, a satisfaction rate means little: such rows are not ranked as best / worst.
MIN_OPINIONS = 3
WEEKS = 12


@dataclass
class Tally:
    """Likes / dislikes of anything (a question, a theme, a group, a user...)."""
    likes: int = 0
    dislikes: int = 0
    served: int = 0
    votes: int = 0
    raters: set = field(default_factory=set)

    def add(self, liked: bool, user_id: int | None = None) -> None:
        if liked:
            self.likes += 1
        else:
            self.dislikes += 1
        if user_id is not None:
            self.raters.add(user_id)

    @property
    def total(self) -> int:
        return self.likes + self.dislikes

    @property
    def rate(self) -> float | None:
        """Share of likes, in %, or None without any opinion."""
        return round(100 * self.likes / self.total, 1) if self.total else None

    @property
    def participation(self) -> float | None:
        """Opinions per vote, in % (who voted could rate)."""
        return round(100 * self.total / self.votes, 1) if self.votes else None

    @property
    def score(self) -> float:
        """Lower bound of the Wilson 95 % interval of the like rate: ranks 9/10 above 1/1."""
        n = self.total
        if not n:
            return 0.0
        z = 1.96
        p = self.likes / n
        return round(100 * (p + z * z / (2 * n) - z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)) / (1 + z * z / n), 1)


def naive_utc(value: datetime.datetime | None) -> datetime.datetime | None:
    """SQLite gives naive datetimes (UTC); other databases aware ones."""
    if value is not None and value.tzinfo is not None:
        value = value.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return value


def now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


def pool_by_id() -> dict[int, dict]:
    return {q["question_id"]: q for q in question_pool}


def localized(value: dict | None, fallback: str) -> str:
    if not value:
        return fallback
    return value.get(get_locale()) or value.get("fr") or value.get("en") or fallback


def theme_label(theme_id: str | None) -> str:
    if not theme_id:
        return "—"
    return localized(question_themes.get(theme_id), theme_id)


def question_info(question_id: int, pool: dict[int, dict] | None = None) -> dict:
    """Text and metadata of a pool question (still listed when it left the pool)."""
    question = (pool if pool is not None else pool_by_id()).get(question_id)
    if not question:
        return {"question_id": question_id, "text": f"#{question_id}", "in_pool": False, "type": None,
                "theme": None, "can_write": False, "multiple": False, "self_vote": True, "item": None,
                "content": {}}
    return {
        "question_id": question_id,
        "text": localized(question.get("content"), f"#{question_id}"),
        "content": question.get("content") or {},
        "in_pool": True,
        "type": (question.get("type") or "").upper() or None,
        "theme": (question.get("theme") or {}).get("id"),
        "can_write": bool(question.get("canWrite")),
        "multiple": bool(question.get("enableMultipleVoting")),
        "self_vote": bool(question.get("enableSelfVote", True)),
        "item": localized(question.get("item_name"), "") or None,
    }


def question_format(info: dict) -> str:
    """How people answer: written answer, multiple vote or a single vote."""
    if info["can_write"]:
        return "written"
    if info["multiple"]:
        return "multiple"
    return "single"


def _opinions():
    """Every opinion with what it is about: (liked, timestamp, user_id, pool question_id, theme, group_id)."""
    return (db.session.query(QuestionFeedbackModel.liked, QuestionFeedbackModel.timestamp, QuestionFeedbackModel.user_id,
                             QuestionModel.question_id, QuestionModel.theme, QuestionModel.group_id)
            .join(QuestionModel, QuestionModel.id == QuestionFeedbackModel.question_id).all())


def _served_and_votes(column) -> tuple[dict, dict]:
    """How many times each value of a QuestionModel `column` was served, and the votes it got."""
    served = dict(db.session.query(column, func.count(QuestionModel.id)).group_by(column).all())
    votes = dict(db.session.query(column, func.count(QuestionVote.id))
                 .join(QuestionModel, QuestionModel.id == QuestionVote.question_id).group_by(column).all())
    return served, votes


def overview() -> dict:
    """Everything the stats page shows, computed in one pass over the opinions."""
    pool = pool_by_id()
    opinions = _opinions()
    current = now()
    week_ago, month_ago = current - datetime.timedelta(days=7), current - datetime.timedelta(days=30)

    overall, last_7, last_30, previous_30 = Tally(), Tally(), Tally(), Tally()
    by_question, by_theme, by_group, by_user = defaultdict(Tally), defaultdict(Tally), defaultdict(Tally), defaultdict(Tally)
    by_type, by_format = defaultdict(Tally), defaultdict(Tally)
    weekdays, hours = Counter(), Counter()
    weeks = defaultdict(Tally)
    this_monday = (current - datetime.timedelta(days=current.weekday())).date()
    first_opinion = last_opinion = None

    for liked, timestamp, user_id, question_id, theme, group_id in opinions:
        timestamp = naive_utc(timestamp)
        info = question_info(question_id, pool)
        overall.add(liked, user_id)
        by_question[question_id].add(liked, user_id)
        by_theme[theme].add(liked, user_id)
        by_group[group_id].add(liked, user_id)
        by_user[user_id].add(liked)
        by_type[info["type"] or "?"].add(liked, user_id)
        by_format[question_format(info)].add(liked, user_id)
        if timestamp:
            first_opinion = min(first_opinion or timestamp, timestamp)
            last_opinion = max(last_opinion or timestamp, timestamp)
            weekdays[timestamp.weekday()] += 1
            hours[timestamp.hour] += 1
            if timestamp >= week_ago:
                last_7.add(liked, user_id)
            if timestamp >= month_ago:
                last_30.add(liked, user_id)
            elif timestamp >= month_ago - datetime.timedelta(days=30):
                previous_30.add(liked, user_id)
            week_start = (timestamp - datetime.timedelta(days=timestamp.weekday())).date()
            if (this_monday - week_start).days < 7 * WEEKS:
                weeks[week_start].add(liked)

    # Served / votes: everything that could have been rated, rated or not.
    served_q, votes_q = _served_and_votes(QuestionModel.question_id)
    served_t, votes_t = _served_and_votes(QuestionModel.theme)
    served_g, votes_g = _served_and_votes(QuestionModel.group_id)
    for key, n in served_q.items():
        by_question[key].served = n
        by_question[key].votes = votes_q.get(key, 0)
    for key, n in served_t.items():
        by_theme[key].served = n
        by_theme[key].votes = votes_t.get(key, 0)
    for key in by_group:
        by_group[key].served = served_g.get(key, 0)
        by_group[key].votes = votes_g.get(key, 0)
    overall.served = sum(served_q.values())
    overall.votes = sum(votes_q.values())
    for key, tally in by_type.items():
        tally.served = sum(n for q, n in served_q.items() if (question_info(q, pool)["type"] or "?") == key)
        tally.votes = sum(n for q, n in votes_q.items() if (question_info(q, pool)["type"] or "?") == key)
    for key, tally in by_format.items():
        tally.served = sum(n for q, n in served_q.items() if question_format(question_info(q, pool)) == key)
        tally.votes = sum(n for q, n in votes_q.items() if question_format(question_info(q, pool)) == key)

    questions = [question_row(question_id, tally, pool) for question_id, tally in by_question.items()]
    rated = [q for q in questions if q["total"]]
    ranked = [q for q in rated if q["total"] >= MIN_OPINIONS]

    groups = {g.id: g for g in GroupModel.query.filter(GroupModel.id.in_(list(by_group))).all()} if by_group else {}
    users = {u.id: u for u in UserModel.query.filter(UserModel.id.in_(list(by_user))).all()} if by_user else {}
    active_users = db.session.query(func.count(UserModel.id)).filter(UserModel.deleted.isnot(True)).scalar() or 0
    voters = db.session.query(func.count(func.distinct(QuestionVote.voterUser_id))).scalar() or 0

    distribution = [0] * 5  # like rate of the ranked questions: 0-20, 20-40, 40-60, 60-80, 80-100 %
    for q in ranked:
        distribution[min(int(q["rate"] // 20), 4)] += 1

    return {
        "kpis": {
            "total": overall.total, "likes": overall.likes, "dislikes": overall.dislikes, "rate": overall.rate,
            "score": overall.score,
            "raters": len(overall.raters), "active_users": active_users, "voters": voters,
            "raters_share": round(100 * len(overall.raters) / voters, 1) if voters else None,
            "served": overall.served, "votes": overall.votes, "participation": overall.participation,
            "questions_rated": len(rated), "questions_served": len(served_q), "pool_size": len(pool),
            "per_question": round(overall.total / len(rated), 1) if rated else 0,
            "per_rater": round(overall.total / len(overall.raters), 1) if overall.raters else 0,
            "last_7": last_7, "last_30": last_30, "previous_30": previous_30,
            "first": first_opinion, "last": last_opinion,
        },
        "weeks": [(start, weeks.get(start, Tally()))
                  for start in (this_monday - datetime.timedelta(weeks=i) for i in range(WEEKS - 1, -1, -1))],
        "weekdays": [weekdays.get(day, 0) for day in range(7)],
        "hours": [hours.get(hour, 0) for hour in range(24)],
        "distribution": distribution,
        "best": sorted(ranked, key=lambda q: (-q["score"], -q["total"], q["question_id"]))[:10],
        "worst": sorted(ranked, key=lambda q: (q["score"], -q["total"], q["question_id"]))[:10],
        "most_rated": sorted(rated, key=lambda q: (-q["total"], q["question_id"]))[:10],
        "divisive": sorted((q for q in ranked if q["likes"] and q["dislikes"]),
                           key=lambda q: (abs(q["rate"] - 50), -q["total"], q["question_id"]))[:10],
        "unrated": sorted((q for q in questions if not q["total"] and q["served"]),
                          key=lambda q: (-q["served"], q["question_id"]))[:10],
        "unrated_count": sum(1 for q in questions if not q["total"] and q["served"]),
        "themes": sorted(({"id": theme, "label": theme_label(theme), **tally_dict(tally)} for theme, tally in by_theme.items()),
                         key=lambda row: (-row["total"], -row["served"], row["label"].lower())),
        "types": sorted(({"id": key, **tally_dict(tally)} for key, tally in by_type.items()), key=lambda row: -row["total"]),
        "formats": sorted(({"id": key, **tally_dict(tally)} for key, tally in by_format.items()), key=lambda row: -row["total"]),
        "groups": sorted(({"id": gid, "group": groups.get(gid), **tally_dict(tally)} for gid, tally in by_group.items()),
                         key=lambda row: (-row["total"], row["id"]))[:15],
        "raters": sorted(({"id": uid, "user": users.get(uid), **tally_dict(tally)} for uid, tally in by_user.items()),
                         key=lambda row: (-row["total"], row["id"]))[:15],
        "generous": sorted(({"id": uid, "user": users.get(uid), **tally_dict(tally)} for uid, tally in by_user.items()
                            if tally.total >= MIN_OPINIONS), key=lambda row: (-row["rate"], -row["total"], row["id"]))[:5],
        "harsh": sorted(({"id": uid, "user": users.get(uid), **tally_dict(tally)} for uid, tally in by_user.items()
                         if tally.total >= MIN_OPINIONS), key=lambda row: (row["rate"], -row["total"], row["id"]))[:5],
        "min_opinions": MIN_OPINIONS,
    }


def tally_dict(tally: Tally) -> dict:
    return {"likes": tally.likes, "dislikes": tally.dislikes, "total": tally.total, "rate": tally.rate,
            "score": tally.score, "served": tally.served, "votes": tally.votes, "participation": tally.participation,
            "raters": len(tally.raters)}


def question_row(question_id: int, tally: Tally, pool: dict[int, dict]) -> dict:
    info = question_info(question_id, pool)
    return {**info, "theme_label": theme_label(info["theme"]), "format": question_format(info), **tally_dict(tally)}


SORTS = {
    "score": lambda q: (q["score"], q["total"]),
    "rate": lambda q: (q["rate"] if q["rate"] is not None else -1, q["total"]),
    "likes": lambda q: (q["likes"], -q["dislikes"]),
    "dislikes": lambda q: (q["dislikes"], -q["likes"]),
    "total": lambda q: (q["total"], q["likes"]),
    "served": lambda q: (q["served"], q["total"]),
    "participation": lambda q: (q["participation"] if q["participation"] is not None else -1, q["total"]),
    "id": lambda q: q["question_id"],
    "theme": lambda q: (q["theme_label"].lower(), q["question_id"]),
}


def question_table(*, sort: str = "total", desc: bool = True, theme: str | None = None, qtype: str | None = None,
                   search: str | None = None, min_opinions: int = 1, rated: str = "rated") -> list[dict]:
    """Every pool question with its tally, filtered and sorted. `rated`: rated, unrated (served, no opinion), all."""
    pool = pool_by_id()
    tallies = defaultdict(Tally)
    for liked, _timestamp, user_id, question_id, *_ in _opinions():
        tallies[question_id].add(liked, user_id)
    served, votes = _served_and_votes(QuestionModel.question_id)
    ids = set(tallies) | set(served) | (set(pool) if rated == "all" else set())
    rows = []
    for question_id in ids:
        tally = tallies[question_id]
        tally.served, tally.votes = served.get(question_id, 0), votes.get(question_id, 0)
        rows.append(question_row(question_id, tally, pool))
    if rated == "rated":
        rows = [q for q in rows if q["total"] >= max(min_opinions, 1)]
    elif rated == "unrated":
        rows = [q for q in rows if not q["total"] and q["served"]]
    if theme:
        rows = [q for q in rows if q["theme"] == theme]
    if qtype:
        rows = [q for q in rows if (q["type"] or "?") == qtype]
    if search:
        term = search.strip().lower()
        if term.lstrip("#").isdigit():
            rows = [q for q in rows if q["question_id"] == int(term.lstrip("#"))]
        else:
            rows = [q for q in rows if term in q["text"].lower()
                    or any(term in (text or "").lower() for text in q["content"].values())]
    return sorted(rows, key=SORTS.get(sort, SORTS["total"]), reverse=desc)


def question_detail(question_id: int) -> dict:
    """One pool question: its tally, every time it was served and every opinion."""
    pool = pool_by_id()
    served = (QuestionModel.query.filter(QuestionModel.question_id == question_id)
              .order_by(QuestionModel.date.desc()).all())
    served_ids = [q.id for q in served]
    votes = dict(db.session.query(QuestionVote.question_id, func.count(QuestionVote.id))
                 .filter(QuestionVote.question_id.in_(served_ids)).group_by(QuestionVote.question_id).all()) if served_ids else {}
    opinions = (QuestionFeedbackModel.query.filter(QuestionFeedbackModel.question_id.in_(served_ids))
                .order_by(QuestionFeedbackModel.timestamp.desc()).all()) if served_ids else []

    total, by_served, by_group = Tally(), defaultdict(Tally), defaultdict(Tally)
    served_by_id = {q.id: q for q in served}
    for opinion in opinions:
        total.add(opinion.liked, opinion.user_id)
        by_served[opinion.question_id].add(opinion.liked)
        by_group[served_by_id[opinion.question_id].group_id].add(opinion.liked)
    total.served, total.votes = len(served), sum(votes.values())
    for q in served:
        by_served[q.id].votes = votes.get(q.id, 0)
        by_group[q.group_id].served += 1
        by_group[q.group_id].votes += votes.get(q.id, 0)

    groups = {g.id: g for g in GroupModel.query.filter(GroupModel.id.in_(list(by_group))).all()} if by_group else {}
    info = question_info(question_id, pool)
    return {
        **info, "theme_label": theme_label(info["theme"]), "format": question_format(info), **tally_dict(total),
        "served_list": [{"instance": q, "group": groups.get(q.group_id), **tally_dict(by_served[q.id])} for q in served],
        "groups": sorted(({"group": groups.get(gid), "id": gid, **tally_dict(t)} for gid, t in by_group.items()),
                         key=lambda row: (-row["total"], -row["served"], row["id"])),
        "opinions": [{"opinion": o, "served": served_by_id[o.question_id], "group": groups.get(served_by_id[o.question_id].group_id)}
                     for o in opinions],
        "exists": bool(served) or info["in_pool"],
    }


def user_feedback(user_id: int) -> Tally:
    tally = Tally()
    for (liked,) in db.session.query(QuestionFeedbackModel.liked).filter(QuestionFeedbackModel.user_id == user_id):
        tally.add(liked)
    return tally
