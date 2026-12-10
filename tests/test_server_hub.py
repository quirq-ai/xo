"""xo serve with the hub on (XO_HUB_URL and XO_HUB_KEY): what xo keeps for a user lives in the hub's
record, not in Clerk's private metadata. SYNTHETIC: the hub here is a stand-in shaped like
space-hub's /-/api/xo/v1/ (cli/src/xo.ts there)."""
from __future__ import annotations

import json
import os
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from xo import server
from xo.client import XoError
from tests.test_server import BOB_KEY, USER_KEY, _Core, _Users, _as, clerk, no_floor  # noqa: F401 - fixtures

HUB_KEY = "hub_key_never_printed_" + "x" * 20
TOKEN = "hub_token_never_printed"


class FakeHub:
    """The hub's records and agents, compare-and-swap like the real one. `race(subject)` runs just
    before a write lands, to play another writer."""

    def __init__(self, race=None, down: bool = False) -> None:
        self.records: dict[str, tuple[int, dict]] = {}
        self.agents: dict[str, dict] = {}
        self.calls: list[tuple] = []
        self.taken: set[str] = set()  # names the hub gave others (orgs, other builders)
        self.race, self.down = race, down

    def _check(self, what, *args):
        self.calls.append((what, *args))
        if self.down:
            raise server.HubError(502, "unreachable")

    def record(self, subject):
        self._check("record", subject)
        version, doc = self.records.get(subject, (0, None))
        return version, json.loads(json.dumps(doc))

    def put(self, subject, version, doc):
        self._check("put", subject, version)
        if self.race:
            self.race, race = None, self.race
            race(self, subject)
        if self.records.get(subject, (0, None))[0] != version:
            raise server.HubConflict()
        self.records[subject] = (version + 1, json.loads(json.dumps(doc)))
        return version + 1

    def agent(self, subject, username, github):
        """The builder of the GitHub account, named after its login (space-hub's xo_link_github)."""
        self._check("agent", subject, username, github)
        name = github["login"].lower()
        if name == "admin":
            raise server.HubConflict('the name "admin" is reserved on this hub; ask the hub\'s admin')
        if name in self.taken:
            raise server.HubConflict(f'cannot sign in as {name}: the name "{name}" is taken on this hub')
        self.agents[subject] = {"agent": name, "token": TOKEN}
        return dict(self.agents[subject])


@pytest.fixture
def hub_env(clerk, monkeypatch):  # noqa: F811
    monkeypatch.setenv("XO_HUB_URL", "https://hub.quirq.dev")
    monkeypatch.setenv("XO_HUB_KEY", HUB_KEY)
    monkeypatch.setattr(server, "SHARE_FLOOR", 0)


def _app(users, hub, lines=None):
    return server.App(server.Config(), clerk=users, core=_Core(), hub=hub,
                      audit=(lines.append if lines is not None else lambda line: None))


def _github(users, user_id, login, uid="583231", status="verified"):
    """`user_id` connected the GitHub account `login` to XO, as Clerk keeps it (SYNTHETIC)."""
    users.users[user_id]["external_accounts"] = [
        {"object": "external_account", "provider": "oauth_google", "provider_user_id": "1", "username": "not-github"},
        {"object": "external_account", "provider": "oauth_github", "provider_user_id": uid, "username": login,
         "verification": {"status": status, "strategy": "oauth_github"}}]
    return users


def _alice(**private):
    return _Users({"user_alice": ("alice", {"stripeId": "cus_1", "projects": ["o/a"], **private}),
                   "user_bob": ("bob", {"stripeId": "cus_9", "projects": ["bobs"]})})


def test_the_hub_is_off_unless_both_variables_are_set(clerk, monkeypatch):  # noqa: F811
    assert server.App(server.Config(), clerk=_alice()).hub is None
    monkeypatch.setenv("XO_HUB_URL", "https://hub.quirq.dev")
    with pytest.raises(XoError, match="both"):
        server.Config()
    monkeypatch.setenv("XO_HUB_KEY", HUB_KEY)
    monkeypatch.setenv("XO_HUB_URL", "http://hub.example.com")
    with pytest.raises(XoError, match="https"):
        server.Config()


def test_a_first_read_copies_xos_keys_out_of_clerk_once_and_leaves_clerk_as_it_was(hub_env):
    users, hub = _alice(spaces=[{"name": "dev", "rev": 1, "projects": []}]), FakeHub()
    app = _app(users, hub)
    assert _as(app, USER_KEY, "/me/projects", method="GET") == (200, {"success": True, "data": {"projects": ["o/a"]}})
    assert hub.records["user_alice"] == (1, {"projects": ["o/a"], "spaces": [{"name": "dev", "rev": 1, "projects": []}]})
    assert _as(app, USER_KEY, "/me/spaces", method="GET")[0] == 200
    assert [c[0] for c in hub.calls] == ["record", "put", "record"]  # copied once
    assert users.patches == []
    assert users.users["user_alice"]["private_metadata"]["projects"] == ["o/a"]


def test_writes_go_to_the_hub_only(hub_env):
    users, hub, lines = _alice(), FakeHub(), []
    status, out = _as(_app(users, hub, lines), USER_KEY, "/me/projects", {"name": "notes"})
    assert status == 200 and out["data"]["projects"] == ["o/a", "notes"]
    assert hub.records["user_alice"][1]["projects"] == ["o/a", "notes"]
    assert users.patches == []
    assert json.loads(lines[-1])["outcome"] == 200


def test_a_racing_write_is_never_lost(hub_env):
    def other_writer(hub, subject):  # another instance adds a project between our read and our write
        version, doc = hub.records[subject]
        hub.records[subject] = (version + 1, {**doc, "projects": doc["projects"] + ["theirs"]})

    users, hub = _alice(), FakeHub()
    app = _app(users, hub)
    _as(app, USER_KEY, "/me/projects", method="GET")  # copied: version 1
    hub.race = other_writer
    status, out = _as(app, USER_KEY, "/me/projects", {"name": "mine"})
    assert status == 200
    assert hub.records["user_alice"][1]["projects"] == ["o/a", "theirs", "mine"]


def test_a_share_copies_the_recipient_first_and_writes_only_their_shared(hub_env):
    users, hub = _alice(), FakeHub()
    app = _app(users, hub)
    status, _ = _as(app, USER_KEY, "/me/share", {"item": "project:o/a", "to": "bob"})
    assert status == 200
    version, bob = hub.records["user_bob"]
    assert bob["projects"] == ["bobs"] and len(bob["shared"]) == 1 and "stripeId" not in bob
    assert users.patches == []
    status, out = _as(app, BOB_KEY, "/me/shared", method="GET")
    assert status == 200 and [e["item"] for e in out["data"]["shared"]] == ["project:o/a"]


def test_me_shows_xos_keys_from_the_hub_and_the_rest_from_clerk(hub_env):
    users, hub = _alice(), FakeHub()
    hub.records["user_alice"] = (4, {"projects": ["from-hub"]})
    status, out = _as(_app(users, hub), USER_KEY, "/me", method="GET")
    assert status == 200
    assert out["data"]["privateMetadata"] == {"stripeId": "cus_1", "projects": ["from-hub"]}


def test_the_hub_down_is_a_502_and_says_so_in_the_audit(hub_env):
    users, lines = _alice(), []
    status, out = _as(_app(users, FakeHub(down=True), lines), USER_KEY, "/me/projects", {"name": "notes"})
    assert status == 502 and out["error"] == "The hub did not answer"
    assert json.loads(lines[-1])["hub"] == "unreachable"
    assert users.patches == []


def test_me_hub_gives_the_builder_of_the_github_account_connected_to_xo(hub_env):
    users, hub, lines = _github(_Users({"user_alice": ("Alice", {})}), "user_alice", "Alice-GH"), FakeHub(), []
    status, out = _as(_app(users, hub, lines), USER_KEY, "/me/hub")
    assert (status, out["data"]) == (200, {"server": "https://hub.quirq.dev", "agent": "alice-gh", "token": TOKEN})
    # The username goes as it is: the hub makes it the display name, and a second name if it can.
    assert hub.calls[-1] == ("agent", "user_alice", "Alice", {"id": "583231", "login": "Alice-GH"})
    assert all(TOKEN not in line for line in lines)


def test_me_hub_without_github_connected_says_where_to_connect_it(hub_env, monkeypatch):
    monkeypatch.setenv("XO_GITHUB_CONNECT_URL", "https://accounts.xo.example/user")
    hub, lines = FakeHub(), []
    status, out = _as(_app(_Users({"user_alice": ("alice", {})}), hub, lines), USER_KEY, "/me/hub")
    assert status == 409 and out["connect"] == "https://accounts.xo.example/user"
    assert out["error"].startswith("Connect GitHub to your XO account first") and "https://accounts.xo.example/user" in out["error"]
    assert hub.calls == [] and json.loads(lines[-1])["outcome"] == 409
    # A GitHub account not verified (yet) is not one.
    users = _github(_Users({"user_alice": ("alice", {})}), "user_alice", "alice", status="unverified")
    assert _as(_app(users, hub), USER_KEY, "/me/hub")[0] == 409 and hub.calls == []


def test_me_hub_with_the_github_login_taken_on_the_hub_says_so(hub_env):
    hub = FakeHub()
    hub.taken.add("alice")
    status, out = _as(_app(_github(_Users({"user_alice": ("alice", {})}), "user_alice", "alice"), hub), USER_KEY, "/me/hub")
    assert status == 409 and out["error"].startswith("The hub cannot give you the name alice:") and "is taken" in out["error"]


@pytest.mark.parametrize("frontend, env, connect", [
    ("https://clerk.xo.builders", None, "https://accounts.xo.builders/user"),
    ("https://happy-cat-12.clerk.accounts.dev", None, "https://happy-cat-12.accounts.dev/user"),
    ("https://clerk.xo.builders", "https://xo.builders/settings/accounts", "https://xo.builders/settings/accounts"),
    ("https://clerk.xo.builders", "http://xo.builders/settings", None),
    ("https://frontend.example.com", None, None),
    (None, None, None)])
def test_where_github_is_connected(monkeypatch, frontend, env, connect):
    if env:
        monkeypatch.setenv("XO_GITHUB_CONNECT_URL", env)
    else:
        monkeypatch.delenv("XO_GITHUB_CONNECT_URL", raising=False)
    assert server._github_connect(frontend) == connect


def test_the_hub_client_passes_on_the_reason_of_a_409(hub_http):
    hub, _, answers = hub_http
    answers.append(_json(409, {"error": 'agent name "admin" is\nreserved'}))
    with pytest.raises(server.HubConflict) as e:
        hub.agent("user_alice", "admin", {"id": "1", "login": "admin"})
    assert e.value.reason == 'agent name "admin" is reserved'
    answers.append((409, b"not json", {}))
    with pytest.raises(server.HubConflict) as e:
        hub.agent("user_alice", "admin", {"id": "1", "login": "admin"})
    assert e.value.reason == ""


def test_me_with_the_hub_down_is_a_502_and_audited(hub_env):
    lines = []
    status, out = _as(_app(_alice(), FakeHub(down=True), lines), USER_KEY, "/me", method="GET")
    assert status == 502 and out["error"] == "The hub did not answer"
    line = json.loads(lines[-1])
    assert (line["route"], line["method"], line["outcome"], line["hub"]) == ("/me", "GET", 502, "unreachable")


def test_a_write_racing_a_slow_hub_stops_retrying_once_it_has_used_the_timeout(hub_env, monkeypatch):
    clock = iter(range(0, 1000, 6))  # every reading of the clock is 6 seconds on
    monkeypatch.setattr(server.time, "monotonic", lambda: next(clock))

    class AlwaysRaced(FakeHub):
        def put(self, subject, version, doc):
            self.race = lambda hub, s: hub.records.__setitem__(s, (hub.records[s][0] + 1, hub.records[s][1]))
            return super().put(subject, version, doc)

    users, hub = _alice(), AlwaysRaced()
    hub.records["user_alice"] = (1, {"projects": ["o/a"]})
    status, _ = _as(_app(users, hub), USER_KEY, "/me/projects", {"name": "mine"})
    assert status == 503
    assert [c[0] for c in hub.calls].count("put") == 2  # not PROJECT_TRIES + 1


def test_admin_metadata_shows_xos_keys_from_the_hub(hub_env):
    from tests.test_server import ADMIN_KEY
    users, hub = _Users({"user_alice": ("alice", {"stripeId": "cus_1", "projects": ["old"]})}), FakeHub()
    hub.records["user_alice"] = (3, {"projects": ["from-hub"], "spaces": []})
    status, out = _as(_app(users, hub), ADMIN_KEY, "/user-metadata/user_alice", method="GET")
    assert status == 200
    assert out["data"]["privateMetadata"] == {"stripeId": "cus_1", "projects": ["from-hub"], "spaces": []}


def test_admin_metadata_refuses_to_edit_xos_keys_in_clerk_with_the_hub_on(hub_env, monkeypatch):
    from tests.test_server import ADMIN_KEY
    monkeypatch.setenv("XO_EDITABLE_PRIVATE_KEYS", "stripeId,projects")
    users, hub, lines = _alice(), FakeHub(), []
    status, out = _as(_app(users, hub, lines), ADMIN_KEY, "/user-metadata/user_alice",
                      {"privateMetadata": {"projects": ["x"]}}, method="PATCH")
    assert status == 422 and "kept in the hub" in out["error"]
    assert users.patches == [] and hub.calls == []
    assert json.loads(lines[-1])["keys"] == ["projects"]
    status, out = _as(_app(users, hub), ADMIN_KEY, "/user-metadata/user_alice",
                      {"privateMetadata": {"stripeId": "cus_2"}}, method="PATCH")
    assert status == 200 and out["data"]["privateMetadata"]["stripeId"] == "cus_2"


def test_admin_metadata_with_the_hub_down_leaves_clerk_unchanged(hub_env):
    from tests.test_server import ADMIN_KEY
    users, lines = _alice(), []
    status, _ = _as(_app(users, FakeHub(down=True), lines), ADMIN_KEY, "/user-metadata/user_alice",
                    {"privateMetadata": {"stripeId": "cus_2"}}, method="PATCH")
    assert status == 502 and users.patches == []
    assert json.loads(lines[-1])["route"] == "/user-metadata"


def test_me_hub_is_a_404_with_the_hub_off(clerk):  # noqa: F811
    status, _ = _as(server.App(server.Config(), clerk=_alice(), core=_Core(), audit=lambda line: None), USER_KEY, "/me/hub")
    assert status == 404


# ---------------------------------------------------------------- the Hub client itself


@pytest.fixture
def hub_http(monkeypatch):
    """A stand-in hub over HTTP: every request it got, and what it answers next."""
    seen: list[dict] = []
    answers: list[tuple[int, bytes, dict]] = []

    class Handler(BaseHTTPRequestHandler):
        def _serve(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            seen.append({"method": self.command, "path": self.path, "auth": self.headers.get("Authorization"),
                         "body": json.loads(raw) if raw else None})
            status, body, extra = answers.pop(0)
            self.send_response(status)
            for k, v in extra.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_PUT = do_POST = _serve

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_x")
    monkeypatch.setenv("XO_HUB_URL", f"http://127.0.0.1:{httpd.server_address[1]}")
    monkeypatch.setenv("XO_HUB_KEY", HUB_KEY)
    yield server.Hub(server.Config()), seen, answers
    httpd.shutdown()


def _json(status, body, **extra):
    return status, json.dumps(body).encode(), extra


def test_the_hub_client_sends_the_key_and_reads_records(hub_http):
    hub, seen, answers = hub_http
    answers += [_json(200, {"version": 0, "doc": None}), _json(200, {"version": 1}), _json(409, {"error": "x"})]
    assert hub.record("user_alice") == (0, None)
    assert hub.put("user_alice", 0, {"projects": []}) == 1
    with pytest.raises(server.HubConflict):
        hub.put("user_alice", 0, {})
    assert [(s["method"], s["path"]) for s in seen] == [("GET", "/-/api/xo/v1/records/user_alice"),
                                                         ("PUT", "/-/api/xo/v1/records/user_alice"),
                                                         ("PUT", "/-/api/xo/v1/records/user_alice")]
    assert all(s["auth"] == f"Bearer {HUB_KEY}" for s in seen)
    assert seen[1]["body"] == {"version": 0, "doc": {"projects": []}}


@pytest.mark.parametrize("answer", [_json(200, {"version": 2, "doc": None}), _json(200, {"version": 0, "doc": {}}),
                                    (200, b"not json", {}), _json(200, [1]), _json(500, {})])
def test_the_hub_client_refuses_odd_answers(hub_http, answer):
    hub, _, answers = hub_http
    answers.append(answer)
    with pytest.raises(server.HubError):
        hub.record("user_alice")


def test_the_hub_client_never_follows_a_redirect(hub_http):
    hub, seen, answers = hub_http
    answers.append((307, b"", {"Location": "https://evil.example/steal"}))
    with pytest.raises(server.HubError):
        hub.record("user_alice")
    assert len(seen) == 1


def test_the_hub_client_quotes_the_user_id(hub_http):
    hub, seen, answers = hub_http
    answers.append(_json(200, {"version": 0, "doc": None}))
    hub.record("user_a/../b")
    assert seen[0]["path"] == "/-/api/xo/v1/records/" + urllib.parse.quote("user_a/../b", safe="")


def test_admin_metadata_of_an_unknown_user_reads_as_with_the_hub_off(hub_env):
    from tests.test_server import ADMIN_KEY
    status, out = _as(_app(_alice(), FakeHub()), ADMIN_KEY, "/user-metadata/user_nobody", method="GET")
    assert (status, out["error"]) == (404, "User not found")


# ---------------------------------------------------------------- signing in to the hub's website

HUB_REDIRECT = "https://hub.quirq.dev/-/login/xo/callback"


@pytest.fixture
def hub_login(hub_env, clerk, monkeypatch):  # noqa: F811
    """The hub and browser login on, and the hub's callback registered with the fake Clerk."""
    from tests.test_server import CLIENT_ID
    monkeypatch.setenv("XO_OAUTH_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("XO_CLERK_FRONTEND_URL", os.environ["CLERK_API_URL"] + "/")
    monkeypatch.setenv("XO_HUB_LOGIN_REDIRECT", HUB_REDIRECT)
    clerk.redirect_uris.add(HUB_REDIRECT)
    return clerk


def _hub_signin(app, body=None, key=HUB_KEY):
    from tests.test_server import VERIFIER
    sent = {"code": "code_1", "verifier": VERIFIER, "redirect": HUB_REDIRECT} if body is None else body
    return app.handle("POST", "/login/hub", {"authorization": f"Bearer {key}"} if key else {}, json.dumps(sent).encode())


def test_hub_sign_in_is_off_until_its_callback_is_set(hub_env, clerk, monkeypatch, capfd):  # noqa: F811
    from tests.test_server import CLIENT_ID
    monkeypatch.setenv("XO_OAUTH_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("XO_CLERK_FRONTEND_URL", os.environ["CLERK_API_URL"] + "/")
    app = _app(_alice(), FakeHub())
    assert "hub" not in app.handle("GET", "/login", {}, None)[1]["data"]
    assert _hub_signin(app)[0] == 404 and clerk.fapi == []
    # Only the hub's own callback turns it on; anything else turns it off and says why.
    for wrong in ("https://evil.example/-/login/xo/callback", "https://hub.quirq.dev/callback"):
        monkeypatch.setenv("XO_HUB_LOGIN_REDIRECT", wrong)
        assert server.Config().hub_login is None
        assert "hub sign-in is off: XO_HUB_LOGIN_REDIRECT must be https://hub.quirq.dev/-/login/xo/callback" \
            in capfd.readouterr().err
    monkeypatch.setenv("XO_HUB_LOGIN_REDIRECT", HUB_REDIRECT)
    monkeypatch.delenv("XO_OAUTH_CLIENT_ID")
    assert server.Config().hub_login is None and "browser login is off" in capfd.readouterr().err


def test_hub_sign_in_is_off_with_the_hub_off(clerk, monkeypatch, capfd):  # noqa: F811
    monkeypatch.setenv("XO_HUB_LOGIN_REDIRECT", HUB_REDIRECT)
    assert server.Config().hub_login is None and "the hub is off" in capfd.readouterr().err


def test_get_login_offers_the_hubs_callback(hub_login):
    status, out = _app(_alice(), FakeHub()).handle("GET", "/login", {}, None)
    assert status == 200 and out["data"]["hub"] == {"redirect": HUB_REDIRECT}
    assert out["data"]["browser"]["redirects"] == list(server.LOGIN_REDIRECTS)  # the CLI's are unchanged
    assert hub_login.fapi == []


def test_hub_sign_in_answers_the_users_builder_and_makes_no_key(hub_login):
    users, hub, lines = _github(_Users({"user_alice": ("Alice", {})}), "user_alice", "alice"), FakeHub(), []
    app = _app(users, hub, lines)
    assert _hub_signin(app) == (200, {"success": True, "data": {"subject": "user_alice", "agent": "alice"}})
    assert hub.calls[-1] == ("agent", "user_alice", "Alice", {"id": "583231", "login": "alice"})
    token, _ = hub_login.fapi
    assert token["form"]["redirect_uri"] == HUB_REDIRECT and "Authorization" not in token["headers"]
    assert hub_login.minted == [] and not any(c["path"].startswith("/v1/api_keys") for c in hub_login.calls)
    assert json.loads(lines[-1]) | {"time": None} == {"time": None, "method": "POST", "route": "/login/hub",
                                                    "keyId": None, "caller": None, "target": "user_alice",
                                                    "outcome": 200}
    assert all(TOKEN not in line and HUB_KEY not in line for line in lines)
    # The code works once.
    status, out = _hub_signin(app)
    assert status == 401 and out["error"].endswith("sign in again")


def test_a_returning_user_gets_the_same_builder(hub_login):
    hub = FakeHub()
    hub.agents["user_alice"] = {"agent": "alice", "token": TOKEN}
    assert _hub_signin(_app(_github(_Users({"user_alice": ("alice", {})}), "user_alice", "alice"), hub))[1]["data"]["agent"] == "alice"
    assert len(hub.agents) == 1


@pytest.mark.parametrize("key", [None, "wrong", HUB_KEY + "x"])
def test_hub_sign_in_needs_the_hubs_key(hub_login, key):
    lines = []
    status, out = _hub_signin(_app(_alice(), FakeHub(), lines), key=key)
    assert status == 401 and out["error"] == "Missing or wrong hub key"
    assert hub_login.fapi == [] and json.loads(lines[-1])["outcome"] == 401


@pytest.mark.parametrize("change, status", [
    ({"redirect": "http://127.0.0.1:8976/callback"}, 400), ({"redirect": "https://evil.example/-/login/xo/callback"}, 400),
    ({"code": "a b"}, 400), ({"verifier": "v" * 42}, 400), ({"extra": 1}, 422), ({"redirect": None}, 400)])
def test_hub_sign_in_refuses_bad_bodies_before_calling_clerk(hub_login, change, status):
    from tests.test_server import VERIFIER
    body = {"code": "code_1", "verifier": VERIFIER, "redirect": HUB_REDIRECT} | change
    assert _hub_signin(_app(_alice(), FakeHub()), body)[0] == status
    assert _hub_signin(_app(_alice(), FakeHub()), {"code": "code_1"})[0] == 422
    assert hub_login.fapi == []


def test_hub_sign_in_without_github_connected_says_where_to_connect_it(hub_login, monkeypatch):
    monkeypatch.setenv("XO_GITHUB_CONNECT_URL", "https://accounts.xo.example/user")
    hub = FakeHub()
    status, out = _hub_signin(_app(_Users({"user_alice": ("al_ice", {})}), hub))
    assert status == 409 and out["connect"] == "https://accounts.xo.example/user" and hub.agents == {}


def test_hub_sign_in_needs_no_username_that_could_name_a_builder(hub_login):
    hub = FakeHub()
    status, out = _hub_signin(_app(_github(_Users({"user_alice": ("al_ice", {})}), "user_alice", "alice"), hub))
    assert status == 200 and out["data"]["agent"] == "alice"


def test_hub_sign_in_with_the_hub_down_is_a_502(hub_login):
    status, out = _hub_signin(_app(_github(_Users({"user_alice": ("alice", {})}), "user_alice", "alice"), FakeHub(down=True)))
    assert status == 502 and out["error"] == "The hub did not answer"


def test_the_cloud_space_count_lives_in_the_hub_and_a_racing_create_is_counted(hub_env, monkeypatch):
    monkeypatch.setenv("XO_MAX_CLOUD_SPACES", "2")

    def other_create(hub, subject):  # another instance counts a create between our read and our write
        version, doc = hub.records[subject]
        hub.records[subject] = (version + 1, {**doc, server.MADE_KEY: doc.get(server.MADE_KEY, 0) + 1})

    users, hub = _alice(), FakeHub()
    app = _app(users, hub)
    assert _as(app, USER_KEY, "/api/core/v1/codex", {})[0] == 201
    hub.race = other_create
    assert _as(app, USER_KEY, "/api/core/v1/codex", {})[0] == 403  # the race took the last one
    assert hub.records["user_alice"][1][server.MADE_KEY] == 2
    assert app.core.calls == [("POST", "/codex", USER_KEY, {})]
    assert users.patches == []  # never in Clerk


# One person, two xo servers (production and development Clerk), one hub: with the same GitHub
# account connected, both read and write one record named after that GitHub account.

PROD_CORE, DEV_CORE = "https://xo.example.com", "https://dev.xo.example.com"


class _OtherClerk(_Users):
    """A second Clerk instance: the same API keys belong to other user ids there (SYNTHETIC)."""

    def verify_key(self, secret: str) -> dict:
        key = super().verify_key(secret)
        return {**key, "subject": key["subject"] + "Prod"}


def _servers(monkeypatch, hub, dev_users=None, prod_users=None, uid="583231"):
    """A development server (dev Clerk, dev XO) and a production one (its own Clerk, prod XO), with
    Alice's GitHub account `uid` connected in both, on one hub."""
    dev_users = dev_users or _github(_alice(), "user_alice", "alice", uid=uid)
    prod_users = prod_users or _github(_OtherClerk({"user_aliceProd": ("alice", {}), "user_bobProd": ("bob", {})}),
                                       "user_aliceProd", "alice", uid=uid)
    monkeypatch.setenv("XO_CORE_API_URL", DEV_CORE)
    dev = _app(dev_users, hub)
    monkeypatch.setenv("XO_CORE_API_URL", PROD_CORE)
    prod = _app(prod_users, hub)
    return dev, prod, dev_users, prod_users


def test_one_github_account_is_one_set_of_projects_on_both_servers(hub_env, monkeypatch):
    hub = FakeHub()
    dev, prod, dev_users, prod_users = _servers(monkeypatch, hub)
    assert _as(dev, USER_KEY, "/me/projects", method="GET")[1]["data"]["projects"] == ["o/a"]  # brought in
    assert _as(prod, USER_KEY, "/me/projects", {"name": "o/b"})[1]["data"]["projects"] == ["o/a", "o/b"]
    dev._me_cache.clear()
    assert _as(dev, USER_KEY, "/me/projects", method="GET")[1]["data"]["projects"] == ["o/a", "o/b"]
    version, doc = hub.records["gh_583231"]
    assert doc["projects"] == ["o/a", "o/b"] and doc[server.JOINED_KEY] == ["user_alice", "user_aliceProd"]
    assert "user_aliceProd" not in hub.records  # a GitHub user's data is in the GitHub record only
    assert dev_users.patches == [] and prod_users.patches == []


def test_spaces_and_the_cap_stay_with_the_xo_platform_that_made_them(hub_env, monkeypatch):
    monkeypatch.setenv("XO_MAX_CLOUD_SPACES", "1")
    hub = FakeHub()
    dev, prod, _, _ = _servers(monkeypatch, hub)
    made = {"kind": "codex", "name": "play", "body": {}}
    assert _as(dev, USER_KEY, "/me/spaces", made)[0] == 200
    assert _as(dev, USER_KEY, "/me/spaces", {**made, "name": "more"})[0] == 403  # dev's one is used
    assert _as(prod, USER_KEY, "/me/spaces", method="GET")[1]["data"]["spaces"] == []  # not prod's XO
    assert _as(prod, USER_KEY, "/me/spaces", made)[0] == 200  # prod's own one, same name is fine
    assert _as(prod, USER_KEY, "/api/core/v1/codex", {})[0] == 403
    doc = hub.records["gh_583231"][1]
    assert set(doc[server.CLOUDS_KEY]) == {"dev.xo.example.com", "xo.example.com"}
    assert all(c[server.MADE_KEY] == 1 and [s["name"] for s in c["spaces"]] == ["play"]
               for c in doc[server.CLOUDS_KEY].values())
    assert "spaces" not in doc and server.MADE_KEY not in doc


def test_two_accounts_of_one_github_on_one_platform_share_one_count(hub_env, monkeypatch):
    """Two Clerk accounts, one GitHub account, one XO platform: one count, so no extra spaces."""
    monkeypatch.setenv("XO_MAX_CLOUD_SPACES", "2")
    monkeypatch.setenv("XO_CORE_API_URL", PROD_CORE)
    hub = FakeHub()
    users = _github(_github(_alice(), "user_alice", "alice"), "user_bob", "alice")
    app = _app(users, hub)
    assert _as(app, USER_KEY, "/api/core/v1/codex", {})[0] == 201
    assert _as(app, BOB_KEY, "/api/core/v1/codex", {})[0] == 201
    assert _as(app, BOB_KEY, "/api/core/v1/codex", {})[0] == 403
    assert _as(app, USER_KEY, "/api/core/v1/codex", {})[0] == 403


def test_joining_brings_an_accounts_own_record_in_once_and_leaves_it_as_it_was(hub_env, monkeypatch):
    monkeypatch.setenv("XO_CORE_API_URL", DEV_CORE)
    own = {"projects": ["o/a", "o/old"], "spaces": [{"name": "dev", "rev": 2, "projects": []},
                                                    {"name": "Same", "rev": 1, "projects": []}],
           server.MADE_KEY: 2, "shared": []}
    there = {"projects": ["o/a", "o/new"], server.JOINED_KEY: ["user_aliceProd"],
             server.CLOUDS_KEY: {"dev.xo.example.com": {"spaces": [{"name": "same", "rev": 5, "projects": []}],
                                                        server.MADE_KEY: 1},
                                 "xo.example.com": {server.MADE_KEY: 3}}}
    hub = FakeHub()
    hub.records = {"user_alice": (4, own), "gh_583231": (7, there)}
    app = _app(_github(_alice(), "user_alice", "alice"), hub)
    assert _as(app, USER_KEY, "/me/projects", method="GET")[1]["data"]["projects"] == ["o/a", "o/new", "o/old"]
    version, doc = hub.records["gh_583231"]
    assert version == 8 and doc[server.JOINED_KEY] == ["user_aliceProd", "user_alice"]
    dev_cloud = doc[server.CLOUDS_KEY]["dev.xo.example.com"]
    assert [s["name"] for s in dev_cloud["spaces"]] == ["same", "dev"]  # by name, case aside: theirs stays
    assert dev_cloud[server.MADE_KEY] == 3  # counts add up: a join never frees a space
    assert doc[server.CLOUDS_KEY]["xo.example.com"] == {server.MADE_KEY: 3}  # the other platform untouched
    assert hub.records["user_alice"] == (4, own)
    app._me_cache.clear()
    puts = sum(c[0] == "put" for c in hub.calls)
    assert _as(app, USER_KEY, "/me/spaces", method="GET")[0] == 200
    assert sum(c[0] == "put" for c in hub.calls) == puts  # joined once only


def test_a_join_that_would_not_fit_brings_only_the_count(hub_env, monkeypatch):
    big = ["o/" + "p" * 90 + str(i) for i in range(40)]
    hub = FakeHub()
    hub.records = {"user_alice": (1, {"projects": big, server.MADE_KEY: 1}),
                   "gh_583231": (1, {"projects": big[:1] + ["o/x" * 30 + str(i) for i in range(30)]})}
    app = _app(_github(_alice(), "user_alice", "alice"), hub)
    assert _as(app, USER_KEY, "/me/projects", method="GET")[0] == 200
    doc = hub.records["gh_583231"][1]
    assert len(doc["projects"]) == 31 and doc[server.JOINED_KEY] == ["user_alice"]
    assert list(doc[server.CLOUDS_KEY].values()) == [{server.MADE_KEY: 1}]


@pytest.mark.parametrize("status", ["unverified", "failed"])
def test_a_github_account_clerk_did_not_verify_keeps_the_accounts_own_record(hub_env, status):
    hub = FakeHub()
    app = _app(_github(_alice(), "user_alice", "alice", status=status), hub)
    assert _as(app, USER_KEY, "/me/projects", {"name": "o/b"})[0] == 200
    assert set(hub.records) == {"user_alice"}


def test_disconnecting_github_goes_back_to_the_accounts_own_record(hub_env, monkeypatch):
    users, hub, now = _github(_alice(), "user_alice", "alice"), FakeHub(), [1000.0]
    app = server.App(server.Config(), clerk=users, core=_Core(), hub=hub, clock=lambda: now[0],
                     audit=lambda line: None)
    assert _as(app, USER_KEY, "/me/projects", {"name": "o/b"})[0] == 200
    users.users["user_alice"]["external_accounts"] = []
    now[0] += server.RECORD_KEY_SECONDS - 1
    assert _as(app, USER_KEY, "/me/projects", {"name": "o/c"})[0] == 200  # still the GitHub record
    now[0] += 2
    assert _as(app, USER_KEY, "/me/projects", {"name": "o/d"})[0] == 200
    assert hub.records["gh_583231"][1]["projects"] == ["o/a", "o/b", "o/c"]
    assert hub.records["user_alice"][1]["projects"] == ["o/a", "o/d"]


def test_a_github_record_xo_did_not_write_is_refused_not_overwritten(hub_env):
    hub = FakeHub()
    hub.records = {"gh_583231": (3, {server.CLOUDS_KEY: {"dev.xo.example.com": ["not", "an", "object"]}})}
    app = _app(_github(_alice(), "user_alice", "alice"), hub)
    status, out = _as(app, USER_KEY, "/me/projects", {"name": "o/b"})
    assert status == 409 and "not as xo wrote it" in out["error"]
    assert hub.records["gh_583231"][0] == 3


def test_a_share_lands_in_the_recipients_github_record(hub_env, no_floor):  # noqa: F811
    hub = FakeHub()
    users = _github(_Users({"user_alice": ("alice", {"projects": ["o/a"]}), "user_bob": ("bob", {})}),
                    "user_bob", "bobgh", uid="77")
    app = _app(users, hub)
    assert _as(app, USER_KEY, "/me/share", {"item": "project:o/a", "to": "bob"})[0] == 200
    assert [e["item"] for e in hub.records["gh_77"][1]["shared"]] == ["project:o/a"]
    assert "user_bob" not in hub.records
    assert [e["item"] for e in _as(app, BOB_KEY, "/me/shared", method="GET")[1]["data"]["shared"]] == ["project:o/a"]


def test_the_view_never_shows_the_records_own_keys(hub_env, monkeypatch):
    hub = FakeHub()
    dev, _, _, _ = _servers(monkeypatch, hub)
    status, out = _as(dev, USER_KEY, "/me", method="GET")
    assert status == 200
    shown = json.dumps(out)
    assert server.CLOUDS_KEY not in shown and server.JOINED_KEY not in shown and "gh_583231" not in shown


def _switching(monkeypatch, hub):
    """One Clerk account on one platform whose GitHub account can be changed, with a clock."""
    monkeypatch.setenv("XO_MAX_CLOUD_SPACES", "2")
    users, now = _alice(), [1000.0]
    app = server.App(server.Config(), clerk=users, core=_Core(), hub=hub, clock=lambda: now[0],
                     audit=lambda line: None)

    def connect(uid):
        if uid:
            _github(users, "user_alice", "alice" + uid, uid=uid)
        else:
            users.users["user_alice"]["external_accounts"] = []
        now[0] += server.RECORD_KEY_SECONDS + 1

    return app, connect


def _made(app, tries=4):
    return sum(_as(app, USER_KEY, "/api/core/v1/codex", {})[0] == 201 for _ in range(tries))


def test_switching_github_accounts_never_gives_one_clerk_account_more_spaces(hub_env, monkeypatch):
    hub = FakeHub()
    app, connect = _switching(monkeypatch, hub)
    made = 0
    for uid in ("111", "222", "333", None):
        connect(uid)
        made += _made(app)
    assert made == 2
    assert hub.records["user_alice"][1][server.MADE_KEY] == 2


def test_disconnecting_and_reconnecting_github_never_gives_more_spaces(hub_env, monkeypatch):
    hub = FakeHub()
    app, connect = _switching(monkeypatch, hub)
    made = 0
    for uid in ("111", None, "111", None):
        connect(uid)
        made += _made(app)
    assert made == 2


def test_a_refused_create_gives_back_to_the_records_it_took_from(hub_env, monkeypatch):
    """The give-back goes to the records the take counted in, even if GitHub changed meanwhile."""
    hub = FakeHub()
    app, connect = _switching(monkeypatch, hub)
    connect("111")
    app.core = _Core(status=422, answer={"success": False})
    real = app.core.forward

    def forward(*args):
        connect(None)  # GitHub disconnected while XO was asked
        return real(*args)

    app.core.forward = forward
    assert _as(app, USER_KEY, "/api/core/v1/codex", {})[0] == 422
    assert hub.records["user_alice"][1][server.MADE_KEY] == 0
    assert list(hub.records["gh_111"][1][server.CLOUDS_KEY].values())[0][server.MADE_KEY] == 0


def test_a_refusal_in_the_github_record_counts_nothing_in_the_own_one(hub_env, monkeypatch):
    monkeypatch.setenv("XO_MAX_CLOUD_SPACES", "1")
    monkeypatch.setenv("XO_CORE_API_URL", PROD_CORE)
    hub = FakeHub()
    users = _github(_github(_alice(), "user_alice", "alice"), "user_bob", "alice")
    app = _app(users, hub)
    assert _as(app, BOB_KEY, "/api/core/v1/codex", {})[0] == 201
    assert _as(app, USER_KEY, "/api/core/v1/codex", {})[0] == 403  # the GitHub account's one is used
    assert hub.records.get("user_alice", (0, {}))[1].get(server.MADE_KEY, 0) == 0


def test_a_refusal_in_the_own_record_gives_the_github_count_back(hub_env, monkeypatch):
    hub = FakeHub()
    app, connect = _switching(monkeypatch, hub)
    connect("111")
    assert _as(app, USER_KEY, "/me/projects", method="GET")[0] == 200  # joined with nothing made
    connect(None)
    assert _made(app) == 2  # made in the own record only
    connect("111")
    assert _as(app, USER_KEY, "/api/core/v1/codex", {})[0] == 403
    assert list(hub.records["gh_111"][1][server.CLOUDS_KEY].values())[0][server.MADE_KEY] == 0


def test_a_github_account_with_no_verification_status_keeps_the_accounts_own_record(hub_env):
    users = _github(_alice(), "user_alice", "alice")
    del users.users["user_alice"]["external_accounts"][1]["verification"]
    hub = FakeHub()
    assert _as(_app(users, hub), USER_KEY, "/me/projects", {"name": "o/b"})[0] == 200
    assert set(hub.records) == {"user_alice"}


def test_xo_platform_names_the_platform_whatever_host_reaches_it(hub_env, monkeypatch):
    monkeypatch.setenv("XO_CORE_API_URL", "https://other-host.example.com")
    monkeypatch.setenv("XO_PLATFORM", "XO.example.com")
    assert server.Config().platform == "xo.example.com"
    monkeypatch.setenv("XO_PLATFORM", "not a name!")
    with pytest.raises(XoError, match="XO_PLATFORM"):
        server.Config()
    monkeypatch.delenv("XO_PLATFORM")
    assert server.Config().platform == "other-host.example.com"
