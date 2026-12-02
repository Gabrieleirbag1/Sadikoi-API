"""Local admin app (src/admin): secret login, dashboard, users, suggestions, bug reports, database browser."""
import re
import sys

import pytest

from admin import create_admin_app, feedback_stats, stats
from admin import __main__ as admin_main
from admin.auth import load_admin_secret
from admin.views.database import DATABASE_MODELS
from admin.views.question_feedback import opinions_url
from db import db
from models import BugReportModel, GroupModel, SuggestionModel, UserModel
from tests import factories

SECRET = "admin-test-secret"
CSRF_RE = re.compile(r'name="csrf_token" type="hidden" value="([^"]+)"')


@pytest.fixture(scope="session")
def admin_app(app):
    """The admin app, on the same throw-away database as the API app."""
    return create_admin_app({
        "TESTING": True,
        "ADMIN_SECRET": SECRET,
        "SQLALCHEMY_DATABASE_URI": app.config["SQLALCHEMY_DATABASE_URI"],
        "UPLOAD_FOLDER": app.config["UPLOAD_FOLDER"],
    })


@pytest.fixture
def anon_admin(admin_app):
    admin_app.extensions["admin_login_limiter"]._hits.clear()
    return admin_app.test_client()


def csrf(client, url: str) -> str:
    return CSRF_RE.search(client.get(url).text).group(1)


def login(client, secret: str = SECRET, next_url: str | None = None):
    query = f"?next={next_url}" if next_url else ""
    return client.post(f"/admin/login/{query}", data={"csrf_token": csrf(client, "/admin/login/"), "secret": secret})


@pytest.fixture
def admin(anon_admin):
    assert login(anon_admin).status_code == 302
    return anon_admin


class TestAuth:
    @pytest.mark.parametrize("url", ["/admin/", "/admin/users/", "/admin/bugs/", "/admin/db/users/"])
    def test_pages_require_the_secret(self, anon_admin, url):
        response = anon_admin.get(url)
        assert response.status_code == 302
        assert response.headers["Location"].startswith("/admin/login/?next=")

    def test_root_redirects_to_dashboard(self, anon_admin):
        assert anon_admin.get("/").headers["Location"] == "/admin/"

    def test_wrong_secret(self, anon_admin):
        response = login(anon_admin, "nope")
        assert response.status_code == 401
        assert "Secret invalide" in response.text
        assert anon_admin.get("/admin/").status_code == 302

    def test_right_secret_goes_to_next(self, anon_admin):
        response = login(anon_admin, next_url="/admin/bugs/")
        assert response.headers["Location"] == "/admin/bugs/"
        assert anon_admin.get("/admin/").status_code == 200

    @pytest.mark.parametrize("next_url", ["//evil.example", "https://evil.example/", "admin"])
    def test_no_open_redirect(self, anon_admin, next_url):
        assert login(anon_admin, next_url=next_url).headers["Location"] == "/admin/"

    def test_login_requires_csrf(self, anon_admin):
        assert anon_admin.post("/admin/login/", data={"secret": SECRET}).status_code == 401
        assert anon_admin.get("/admin/").status_code == 302

    def test_brute_force_is_limited(self, anon_admin):
        for _ in range(5):
            assert login(anon_admin, "nope").status_code == 401
        assert login(anon_admin).status_code == 429

    def test_logout(self, admin):
        admin.get("/admin/login/logout/")
        assert admin.get("/admin/").status_code == 302

    def test_changing_the_secret_logs_out(self, admin, admin_app, monkeypatch):
        monkeypatch.setitem(admin_app.config, "ADMIN_SECRET", "rotated")
        assert admin.get("/admin/").status_code == 302

    def test_security_headers(self, anon_admin):
        headers = anon_admin.get("/admin/login/").headers
        assert headers["X-Frame-Options"] == "DENY"
        assert headers["Cache-Control"] == "no-store"

    def test_secret_is_generated_then_reused(self, tmp_path):
        path = tmp_path / ".admin.secrets"
        secret = load_admin_secret(str(path))
        assert len(secret) >= 24
        assert load_admin_secret(str(path)) == secret


class TestDashboard:
    def test_kpis(self, admin, world, ctx):
        with ctx():
            factories.make_user("gone", deleted=True)
            factories.make_message(world.group, world.member)
            factories.make_bug_report(world.member)
            factories.make_bug_report(world.member, status="resolved")
            factories.make_suggestion(world.admin)
            kpis = stats.get_kpis()
            top = stats.top_groups()
        assert (kpis["users_total"], kpis["users_active"], kpis["users_disabled"]) == (5, 4, 1)
        assert kpis["users_new_7d"] == 5
        assert (kpis["groups_total"], kpis["groups_avg_members"]) == (2, 1.5)
        assert (kpis["messages_total"], kpis["messages_7d"]) == (1, 1)
        assert (kpis["bugs_open"], kpis["bugs_resolved"], kpis["suggestions_total"]) == (1, 1, 1)
        assert [(g.id, n_messages, n_members) for g, n_messages, n_members in top][0] == (world.group.id, 1, 2)

        page = admin.get("/admin/").text
        assert "Crash" in page and "Qui dort le plus ?" in page and "member" in page

    def test_empty_database(self, admin):
        assert admin.get("/admin/").status_code == 200

    def test_theme_counts(self, admin, world, ctx, admin_app):
        # world: two groups on ["connerie", "style"]; plus one on "style" only and one on a removed theme.
        with ctx():
            factories.make_group(world.member, themes=["style"], name="Stylish")
            factories.make_group(world.member, themes=["gone_theme", "style"], name="Old")
        with admin_app.test_request_context(headers={"Accept-Language": "en"}):
            counts = [(row["id"], row["label"], row["count"]) for row in stats.theme_counts()]
        assert counts == [("style", "style", 4), ("connerie", "stupidity", 2), ("gone_theme", "gone_theme", 1)]

        page = admin.get("/admin/").text
        # The admin is in French by default.
        assert "Thèmes les plus sélectionnés" in page and "4 groupe(s)" in page

    def test_unselected_theme_is_listed(self, world, ctx, admin_app):
        with ctx():
            group = db.session.get(GroupModel, world.other_group.id)
            group.themes = ["style"]
            db.session.commit()
        with admin_app.test_request_context(headers={"Accept-Language": "fr"}):
            counts = {row["id"]: row["count"] for row in stats.theme_counts()}
        assert counts == {"style": 2, "connerie": 1}

    def test_question_ratings(self, admin, world, ctx, admin_app):
        with ctx():
            funny_today = factories.make_question(world.group, question_id=1)
            funny_before = factories.make_question(world.other_group, question_id=1, days_ago=3)
            joke = factories.make_question(world.group, question_id=2, days_ago=1)
            factories.make_question_feedback(funny_today, world.admin, liked=True)
            factories.make_question_feedback(funny_today, world.member, liked=True)
            factories.make_question_feedback(funny_before, world.other, liked=False)
            factories.make_question_feedback(joke, world.admin, liked=False)
            factories.make_question_feedback(joke, world.member, liked=False)
            kpis = stats.get_kpis()
        with admin_app.test_request_context(headers={"Accept-Language": "en"}):
            most_liked, most_disliked = stats.question_ratings()
        assert (kpis["question_likes"], kpis["question_dislikes"]) == (2, 3)
        assert [(q["question_id"], q["text"], q["likes"], q["dislikes"]) for q in most_liked] == [
            (1, "Who is the funniest?", 2, 1)]
        assert [(q["question_id"], q["likes"], q["dislikes"]) for q in most_disliked] == [(2, 0, 2), (1, 2, 1)]

        page = admin.get("/admin/").text
        assert "Avis sur les questions" in page and "Qui est le plus drôle ?" in page

    def test_question_left_the_pool(self, world, ctx, admin_app):
        with ctx():
            question = factories.make_question(world.group, question_id=42)
            factories.make_question_feedback(question, world.admin, liked=True)
        with admin_app.test_request_context():
            most_liked, _ = stats.question_ratings()
        assert most_liked[0]["text"] == "#42"

    def test_profile_pictures(self, admin, admin_app, ctx, world):
        import os
        os.makedirs(admin_app.config["UPLOAD_FOLDER"], exist_ok=True)
        with open(os.path.join(admin_app.config["UPLOAD_FOLDER"], "pic.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n")
        with ctx():
            db.session.get(UserModel, world.member.id).profile_picture = "pic.png"
            db.session.commit()
        assert "/admin/uploads/pic.png" in admin.get("/admin/users/").text
        assert admin.get("/admin/uploads/pic.png").status_code == 200
        assert admin.get("/admin/uploads/../app.py").status_code == 404


class TestUsers:
    def test_list(self, admin, world):
        page = admin.get("/admin/users/").text
        assert world.member.email in page
        assert f"/admin/users/toggle/{world.member.id}/" in page
        assert admin.get("/admin/users/?search=outsider").status_code == 200

    def test_toggle_deactivates_then_reactivates(self, admin, world, ctx, login_as):
        api = login_as(world.member)
        assert api.get("/api/groups/user/").status_code == 200

        token = csrf(admin, "/admin/users/")
        response = admin.post(f"/admin/users/toggle/{world.member.id}/", data={"csrf_token": token, "url": "/admin/users/"})
        assert response.headers["Location"] == "/admin/users/"
        with ctx():
            user = db.session.get(UserModel, world.member.id)
            assert (user.deleted, user.session_version) == (True, 1)
        assert api.get("/api/groups/user/").status_code == 401

        admin.post(f"/admin/users/toggle/{world.member.id}/", data={"csrf_token": token})
        with ctx():
            user = db.session.get(UserModel, world.member.id)
            assert (user.deleted, user.session_version) == (False, 2)
        assert login_as(world.member, session_version=2).get("/api/groups/user/").status_code == 200

    def test_toggle_requires_csrf(self, admin, world, ctx):
        admin.post(f"/admin/users/toggle/{world.member.id}/", data={"url": "/admin/users/"})
        with ctx():
            assert db.session.get(UserModel, world.member.id).deleted is False

    def test_toggle_unknown_user(self, admin):
        assert admin.post("/admin/users/toggle/1/", data={"csrf_token": csrf(admin, "/admin/users/")}).status_code == 404

    def test_bulk_actions(self, admin, world, ctx):
        ids = [str(world.member.id), str(world.outsider.id)]
        token = csrf(admin, "/admin/users/")
        admin.post("/admin/users/action/", data={"csrf_token": token, "action": "disable", "rowid": ids})
        with ctx():
            assert {u.username for u in UserModel.query.filter_by(deleted=True)} == {"member", "outsider"}
        admin.post("/admin/users/action/", data={"csrf_token": token, "action": "enable", "rowid": ids})
        with ctx():
            assert UserModel.query.filter_by(deleted=True).count() == 0

    def test_no_create_or_delete(self, admin, world):
        assert admin.get("/admin/users/new/").status_code in (302, 403, 404)
        assert admin.post("/admin/users/delete/", data={"id": world.member.id}).status_code in (302, 403, 404)
        assert admin.get(f"/admin/users/details/?id={world.member.id}").status_code == 200


class TestFeedback:
    def test_suggestions_show_their_author(self, admin, world, ctx):
        with ctx():
            factories.make_suggestion(world.member, "Qui ronfle ?")
        page = admin.get("/admin/suggestions/").text
        assert "Qui ronfle ?" in page and world.member.email in page
        assert admin.get("/admin/suggestions/?search=member").status_code == 200

    def test_delete_suggestion(self, admin, world, ctx):
        with ctx():
            suggestion_id = factories.make_suggestion(world.member)
        admin.post("/admin/suggestions/delete/", data={"id": suggestion_id, "csrf_token": csrf(admin, "/admin/suggestions/")})
        with ctx():
            assert SuggestionModel.query.count() == 0

    def test_bug_list_and_details(self, admin, world, ctx):
        with ctx():
            bug_id = factories.make_bug_report(world.member, "Vote KO", description="Line 1\nLine 2")
        page = admin.get("/admin/bugs/").text
        assert "Vote KO" in page and world.member.email in page
        details = admin.get(f"/admin/bugs/details/?id={bug_id}").text
        assert "Line 1\nLine 2" in details and "Ouvert" in details

    def test_inline_status_update(self, admin, world, ctx):
        with ctx():
            bug_id = factories.make_bug_report(world.member)
        response = admin.post("/admin/bugs/ajax/update/", data={
            "list_form_pk": bug_id, "status": "in_progress", "csrf_token": csrf(admin, "/admin/bugs/")})
        assert response.status_code == 200
        with ctx():
            assert db.session.get(BugReportModel, bug_id).status == "in_progress"

    def test_invalid_status_is_rejected(self, admin, world, ctx):
        with ctx():
            bug_id = factories.make_bug_report(world.member)
        admin.post(f"/admin/bugs/edit/?id={bug_id}", data={"status": "lost", "csrf_token": csrf(admin, "/admin/bugs/")})
        with ctx():
            assert db.session.get(BugReportModel, bug_id).status == "open"
            with pytest.raises(ValueError):
                BugReportModel(status="lost")

    @pytest.mark.parametrize("url", ["/admin/bugs/", "/admin/suggestions/"])
    def test_author_filter(self, admin, world, ctx, url):
        with ctx():
            for user in (world.member, world.outsider):
                factories.make_bug_report(user, f"bug-{user.username}")
                factories.make_suggestion(user, f"idea-{user.username}")
        arg = re.search(r'"Auteur": \[\{"arg": "(\d+)"', admin.get(url).text).group(1)
        page = admin.get(f"{url}?flt0_{arg}=outs").text
        assert "-outsider" in page and "-member" not in page

    def test_bulk_status(self, admin, world, ctx):
        with ctx():
            ids = [str(factories.make_bug_report(world.member)) for _ in range(2)]
        token = csrf(admin, "/admin/bugs/")
        for action, expected in [("mark_resolved", "resolved"), ("mark_in_progress", "in_progress"), ("mark_open", "open")]:
            admin.post("/admin/bugs/action/", data={"csrf_token": token, "action": action, "rowid": ids})
            with ctx():
                assert {b.status for b in BugReportModel.query} == {expected}


class TestDatabaseBrowser:
    def test_every_table_is_browsable(self, admin, world, ctx):
        with ctx():
            question = factories.make_question(world.group)
            factories.make_vote(question, world.member, [world.admin])
            factories.make_message(world.group, world.member)
            factories.make_invitation(world.group)
            factories.make_item(world.member, world.group)
            factories.make_question_feedback(question, world.member)
        for model in DATABASE_MODELS:
            url = f"/admin/db/{model.__tablename__}/"
            response = admin.get(url)
            assert response.status_code == 200, url
            assert "pbkdf2" not in response.text
            match = re.search(r'href="(/admin/db/[^"]+/details/\?id=[^"&]+)', response.text)
            if match:
                assert admin.get(match.group(1).replace("&amp;", "&")).status_code == 200

    def test_read_only(self, admin, world):
        assert admin.get(f"/admin/db/groups/edit/?id={world.group.id}").status_code in (302, 403, 404)

    def test_search_and_filters(self, admin, world):
        assert admin.get("/admin/db/users/?search=member").status_code == 200
        assert admin.get("/admin/db/chat_messages/?flt0_0=hello").status_code == 200


class TestLanguages:
    def test_french_by_default(self, admin, world):
        page = admin.get("/admin/users/").text
        assert "Utilisateurs" in page and "Déconnexion" in page and "Ajouter un filtre" in page

    def test_browser_language_is_used(self, admin, world):
        page = admin.get("/admin/users/", headers={"Accept-Language": "en-US,en;q=0.9"}).text
        assert "Logout" in page and "Add Filter" in page

    def test_switch_to_english_and_back(self, admin, world, ctx):
        response = admin.get("/admin/login/language/en/?next=/admin/users/")
        assert response.headers["Location"] == "/admin/users/"
        page = admin.get("/admin/users/").text
        assert "Users" in page and "Logout" in page and "Signed up" in page and "Add Filter" in page
        assert "Utilisateurs" not in page

        token = csrf(admin, "/admin/users/")
        admin.post(f"/admin/users/toggle/{world.member.id}/", data={"csrf_token": token})
        assert "member&#39;s account disabled." in admin.get("/admin/users/").text

        admin.get("/admin/login/language/fr/")
        assert "Utilisateurs" in admin.get("/admin/users/").text

    @pytest.mark.parametrize("url", ["/admin/", "/admin/bugs/", "/admin/suggestions/", "/admin/db/users/"])
    def test_pages_render_in_english(self, admin, world, ctx, url):
        with ctx():
            bug_id = factories.make_bug_report(world.member)
            factories.make_suggestion(world.member)
        admin.get("/admin/login/language/en/")
        page = admin.get(url).text
        assert "Add Filter" in page or "Active users" in page
        assert admin.get(f"/admin/bugs/details/?id={bug_id}").text.count("Open") >= 1

    def test_unknown_language_is_ignored(self, admin):
        admin.get("/admin/login/language/de/")
        assert "Déconnexion" in admin.get("/admin/").text

    def test_language_survives_login_and_logout(self, anon_admin):
        anon_admin.get("/admin/login/language/en/")
        assert "Sign in" in anon_admin.get("/admin/login/").text
        login(anon_admin)
        assert "Logout" in anon_admin.get("/admin/").text
        anon_admin.get("/admin/login/logout/")
        assert "Sign in" in anon_admin.get("/admin/login/").text

    def test_no_open_redirect(self, anon_admin):
        assert anon_admin.get("/admin/login/language/en/?next=//evil.example").headers["Location"] == "/admin/"


class TestEntrypoint:
    def test_refuses_a_public_host(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["admin", "--host", "0.0.0.0"])
        with pytest.raises(SystemExit):
            admin_main.main()

    def test_refuses_a_missing_database(self, monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "argv", ["admin", "--db", str(tmp_path / "nope.db")])
        with pytest.raises(SystemExit):
            admin_main.main()

    def test_runs_on_localhost(self, monkeypatch, tmp_path, app):
        db_file = tmp_path / "local.db"
        db_file.touch()
        calls = []
        monkeypatch.setattr(admin_main, "create_admin_app", lambda config: type("App", (), {
            "run": lambda self, **kwargs: calls.append((config, kwargs))})())
        monkeypatch.setattr(sys, "argv", ["admin", "--db", str(db_file), "--port", "9000"])
        admin_main.main()
        assert calls[0][0]["SQLALCHEMY_DATABASE_URI"].endswith("local.db")
        assert calls[0][1]["host"] == "127.0.0.1" and calls[0][1]["port"] == 9000


@pytest.fixture
def rated(world, ctx):
    """Question 1 ("Who is the funniest?") served in both groups: 2 likes + 1 dislike.
    Question 2 ("Write a joke", written answer): 2 dislikes.
    Question 42 (out of the pool): served with one vote and no opinion."""
    with ctx():
        funny = factories.make_question(world.group, question_id=1)
        funny_other = factories.make_question(world.other_group, question_id=1, days_ago=3)
        joke = factories.make_question(world.group, question_id=2, days_ago=1, theme="style", can_write=True)
        unrated = factories.make_question(world.group, question_id=42, days_ago=2)
        for question, voters in ((funny, [world.admin, world.member]), (funny_other, [world.other]),
                                 (joke, [world.admin, world.member]), (unrated, [world.admin])):
            for voter in voters:
                factories.make_vote(question, voter, [voter])
        factories.make_question_feedback(funny, world.admin, liked=True)
        factories.make_question_feedback(funny, world.member, liked=True)
        factories.make_question_feedback(funny_other, world.other, liked=False)
        factories.make_question_feedback(joke, world.admin, liked=False)
        factories.make_question_feedback(joke, world.member, liked=False)
    return world


class TestQuestionFeedback:
    def test_overview(self, rated, admin_app):
        with admin_app.test_request_context(headers={"Accept-Language": "en"}):
            data = feedback_stats.overview()
        k = data["kpis"]
        assert (k["total"], k["likes"], k["dislikes"], k["rate"]) == (5, 2, 3, 40.0)
        assert (k["raters"], k["voters"], k["raters_share"]) == (3, 3, 100.0)
        assert (k["served"], k["votes"], k["participation"]) == (4, 6, 83.3)
        assert (k["questions_rated"], k["questions_served"], k["per_question"]) == (2, 3, 2.5)
        assert k["last_7"].total == 5 and sum(t.total for _, t in data["weeks"]) == 5
        # Only q1 has the minimum number of opinions to be ranked.
        assert [q["question_id"] for q in data["best"]] == [1] and data["best"][0]["text"] == "Who is the funniest?"
        assert [q["question_id"] for q in data["most_rated"]] == [1, 2]
        assert [(q["question_id"], q["served"]) for q in data["unrated"]] == [(42, 1)] and data["unrated_count"] == 1
        themes = {row["id"]: (row["likes"], row["dislikes"], row["served"], row["votes"]) for row in data["themes"]}
        assert themes == {"connerie": (2, 1, 3, 4), "style": (0, 2, 1, 2)}
        assert {row["id"]: row["total"] for row in data["formats"]} == {"single": 3, "written": 2}
        assert {row["id"]: (row["likes"], row["dislikes"]) for row in data["groups"]} == {
            rated.group.id: (2, 2), rated.other_group.id: (0, 1)}
        assert data["raters"][0]["user"].username in {"admin", "member"} and data["raters"][0]["total"] == 2
        assert sum(data["weekdays"]) == sum(data["hours"]) == 5

    def test_wilson_score_prefers_more_evidence(self):
        many, single = feedback_stats.Tally(likes=9, dislikes=1), feedback_stats.Tally(likes=1)
        assert many.score > single.score > 0
        assert feedback_stats.Tally().score == 0 and feedback_stats.Tally().rate is None

    def test_question_table(self, rated, admin_app):
        with admin_app.test_request_context(headers={"Accept-Language": "en"}):
            table = feedback_stats.question_table
            assert [q["question_id"] for q in table(sort="dislikes")] == [2, 1]
            assert [q["question_id"] for q in table(sort="rate", desc=False)] == [2, 1]
            assert [q["question_id"] for q in table(min_opinions=3)] == [1]
            assert [q["question_id"] for q in table(theme="style")] == [2]
            assert [q["question_id"] for q in table(search="joke")] == [2]
            assert [q["question_id"] for q in table(search="blague")] == [2]  # any language
            assert [q["question_id"] for q in table(search="#1")] == [1]
            assert [q["question_id"] for q in table(rated="unrated")] == [42]
            assert sorted(q["question_id"] for q in table(rated="all")) == [1, 2, 42]

    def test_question_detail(self, rated, admin_app):
        with admin_app.test_request_context():
            detail = feedback_stats.question_detail(1)
        assert (detail["likes"], detail["dislikes"], detail["served"], detail["votes"]) == (2, 1, 2, 3)
        assert len(detail["served_list"]) == 2 and len(detail["opinions"]) == 3
        assert {row["id"]: row["total"] for row in detail["groups"]} == {rated.group.id: 2, rated.other_group.id: 1}

    @pytest.mark.parametrize("url", [
        "/admin/question-feedback/", "/admin/question-feedback/questions/",
        "/admin/question-feedback/questions/?rated=all&sort=score&order=asc&theme=style&type=%3F&min=x&page=9",
        "/admin/question-feedback/questions/?rated=unrated&q=%2342", "/admin/question-feedback/question/1/",
        "/admin/question-feedback/question/42/", "/admin/question-feedback/opinions/",
    ])
    def test_pages(self, admin, rated, url):
        response = admin.get(url)
        assert response.status_code == 200
        assert "Avis sur les questions" in response.text  # menu

    def test_stats_page_content(self, admin, rated):
        page = admin.get("/admin/question-feedback/").text
        assert "Qui est le plus drôle ?" in page and "Les mieux notées" in page and "40.0 %" in page
        assert f'data-uid="{rated.admin.id}"' in page

    def test_unknown_question(self, admin, rated):
        assert admin.get("/admin/question-feedback/question/999/").status_code == 404

    def test_requires_the_secret(self, anon_admin):
        for url in ("/admin/question-feedback/", "/admin/question-feedback/opinions/", "/admin/question-feedback/question/1/"):
            assert anon_admin.get(url).status_code == 302

    def test_opinions_filtered_by_user_and_question(self, admin, rated, admin_app):
        with admin_app.test_request_context():
            by_member = opinions_url(user_id=rated.member.id)
            by_question = opinions_url(question_id=2)
        page = admin.get(by_member).text
        assert page.count('<td class="col-liked">') == 2
        assert page.count(f'data-uid="{rated.member.id}"') == 2 and f'data-uid="{rated.other.id}"' not in page
        assert admin.get(by_question).text.count('<td class="col-liked">') == 2


class TestUserIds:
    def test_card(self, admin, rated, ctx):
        with ctx():
            factories.make_message(rated.group, rated.member)
            factories.make_suggestion(rated.member)
        card = admin.get(f"/admin/users/card/{rated.member.id}/")
        assert card.status_code == 200
        text = card.text
        assert "member" in text and f"#{rated.member.id}" in text and "member@example.com" in text
        assert "Team" in text  # current group
        assert "👍 1" in text and "👎 1" in text and "1</b> messages" in text

    def test_unknown_card(self, admin):
        response = admin.get("/admin/users/card/123/")
        assert response.status_code == 404 and "#123" in response.text

    def test_card_requires_the_secret(self, anon_admin, world):
        assert anon_admin.get(f"/admin/users/card/{world.member.id}/").status_code == 302

    @pytest.mark.parametrize("query", ["{id}", "%23{id}", "+{id}+"])
    def test_find_by_id(self, admin, world, query):
        response = admin.get("/admin/users/find/?id=" + query.format(id=world.member.id))
        assert response.headers["Location"] == f"/admin/users/details/?id={world.member.id}"

    @pytest.mark.parametrize("query", ["999", "abc", ""])
    def test_find_unknown(self, admin, world, query):
        response = admin.get(f"/admin/users/find/?id={query}")
        assert response.headers["Location"] == "/admin/users/"
        assert "Aucun utilisateur" in admin.get("/admin/users/").text

    def test_search_by_exact_id(self, admin, world):
        page = admin.get(f"/admin/users/?search={world.member.id}").text
        assert world.member.email in page and world.admin.email not in page
        assert world.admin.email in admin.get("/admin/users/?search=admin").text

    def test_ids_everywhere(self, admin, rated, ctx):
        with ctx():
            factories.make_suggestion(rated.member)
            factories.make_bug_report(rated.admin)
        for url, user in (("/admin/users/", rated.member), ("/admin/suggestions/", rated.member),
                          ("/admin/bugs/", rated.admin), ("/admin/", rated.admin),
                          ("/admin/db/question_vote/", rated.member), ("/admin/db/group_user/", rated.member),
                          ("/admin/db/users/", rated.member), (f"/admin/users/details/?id={rated.member.id}", rated.member)):
            assert f'class="sk-uid" href="/admin/users/details/?id={user.id}" data-uid="{user.id}"' in admin.get(url).text, url

    def test_popup_assets(self, admin, admin_app):
        page = admin.get("/admin/").text
        assert 'name="sk-user-card" content="/admin/users/card/0/"' in page and "admin.js" in page
        assert 'action="/admin/users/find/"' in page
        assert "sk-user-card" not in admin_app.test_client().get("/admin/login/").text
        assert admin.get("/static/admin.js").status_code == 200
