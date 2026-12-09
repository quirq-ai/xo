"""xo: the command line for the XO Cloud core API (dev.xo.builders/api/core/v1, through the xo server).

    xo ENDPOINT [ACTION] [--flag VALUE ...]  one command per API endpoint, made from the spec:
                                            GET /spaces/{spaceId} is `xo spaces --space-id ID` (bare
                                            `xo spaces` lists your spaces); the space creates
                                            (POST /openclaw, ...) are kinds of `xo create space`
                                            instead. Its parameters and body
                                            fields are its flags, nested fields too
                                            (--providers-anthropic-api-key); `xo ENDPOINT --help`
                                            lists them. A path with several methods has actions
                                            (list, get, create, update, replace, delete).
    xo ops [FILTER]                         list the API's operations: id, method, path, summary.
                                            FILTER keeps those whose id, path or tag contains it.
    xo call OPERATION [--param NAME=VALUE ...] [--data JSON|@FILE|-] [--field KEY=VALUE ...]
                                            run one operation from the spec. --param fills path,
                                            query and header parameters; --data or --field give the
                                            JSON body.
    xo api METHOD PATH [--query NAME=VALUE ...] [--data JSON|@FILE|-] [--field KEY=VALUE ...]
                                            send any request, spec or not. Through the xo server
                                            only the creates and GET /spaces/{id} pass; for the
                                            rest, add --url https://dev.xo.builders with
                                            $XO_API_KEY or --api-key - (not the saved key).
    xo serve [--host H] [--port P]          run the xo server: it answers `xo me` (and the admin-only
                                            /user-metadata route) with the Clerk credentials it holds,
                                            and passes the creates and GET /spaces/{id} on to XO's
                                            core API.
    xo login [xo|me|github] [--key] [--url URL]
                                            log in to every service the xo server lists (or the one
                                            named): me (the xo server) and xo take your API key, unless
                                            a saved key still works. When the xo server has browser
                                            login, you sign in to XO in your browser and the server
                                            sends your key; otherwise, with --key, or with a key piped
                                            in, it is asked for without showing it. When the xo server
                                            keeps a quirq hub, your hub agent's token goes to the hub's
                                            client (spacehub). github runs gh auth
                                            login for github.com, unless gh is already connected.
    xo status                               each service, its address, and whether you are logged in.
    xo projects [add NAME]                  show the projects list in your private metadata, or add
                                            NAME to it. The xo server makes the change and writes only
                                            that list; xo sends just the name.
    xo create project NAME [GITHUB-URL]     add a project and make its folder here. Give a name, a
                                            GitHub URL, or both: a GitHub project is called by its repo's
                                            name (headscale, from juanfont/headscale), cloned into
                                            ./headscale and listed with its owner; any other name gets
                                            `git init` (its repo can be added later with xo connect
                                            NAME --repo URL).
    xo create space [NAME [KIND [flags]]]   with a KIND (claude-code, codex, antigravity, hermes,
                                            openclaw, xo-cowork, nebius-openclaw): create a space on XO
                                            named NAME there too, and record it in your spaces. With no
                                            KIND, after you say yes: the folder ./NAME (or, with no NAME,
                                            this folder, named after itself) becomes a space: one branch
                                            per git repo in it and an index listing them, in its .git (a
                                            new one, or the repository already there, whose own branches
                                            stay as they are), pushed to GitHub (public), nothing on XO.
    xo connect PROJECT SPACE [--ref R]      set PROJECT in SPACE at ref R (default main); the names
                                            need no project: or space: in front, and xo connect
                                            SPACE PROJECT works too (when both names are your
                                            projects, the one that is a space is SPACE). A
                                            PROJECT not in your projects yet (a plain name,
                                            OWNER/REPO or a GitHub URL) is added to them first;
                                            a plain name close to one of yours, or one that could
                                            be the space, needs project:NAME.
    xo connect PROJECT --repo URL           give PROJECT, made with a name only, its GitHub repo; it
                                            is recorded as OWNER/REPO and its folder becomes ./REPO.
    xo connect SPACE [--id ID]              a new space entry SPACE in your metadata (refused for a
                                            name in your projects: say space:NAME); --id ties it to
                                            an XO space you already have.
    xo list [projects | spaces | shared]    show your projects, your spaces, or the invites shared
                                            with you; with nothing after it, your projects and spaces.
    xo spaces                               the spaces linked to your account (xo list spaces); with
                                            --space-id ID, XO's connection URLs for that space.
    xo share space:S|project:P USERNAME     invite that user to a copy of the space (its name and
                                            projects) or the project, and print a note to send them:
                                            how to install xo and take the invite.
    xo accept ID [--as NAME] [--yes]        show invite ID (from xo list shared), ask, then add a
                                            shared space as a space of your own.
    xo accept ID --space S [--ref R]        the same for a shared project: into your space S, at
                                            ref R (default main).
    xo reject ID                            take invite ID off your list (its sender can share again).
    xo install project:P | space:S          clone or fetch P here; for a space, each of its projects
                                            into ./S/ at its ref. A GitHub project's folder is its repo's
                                            name; call it by that name, or by OWNER/REPO when two of
                                            your projects share it.
    xo update project:P | space:S           push P's branch (never forced); for a space, push each
                                            branch with new commits (to the quirq hub once xo login
                                            found one, not to GitHub), then record the refs checked
                                            out under ./S/ (refused if the space moved on).
    xo sync project:P | space:S             pull --rebase and push P; for a space, rebase on the
                                            upstream (or the hub's branch), take the space's
                                            changes, keep yours, then record the result.
    (the xo key step:)                      ask for your API key without showing it, check it with
                                            XO through the xo server, and save it with the URL.
    xo logout                               delete the saved key, URL and addresses; asks before
                                            logging gh out of github.com.

A request that is not a GET changes things on XO, so it prints one line on stderr first; a create
that stores your API key in the new space says so on a second line. --dry-run prints the request
and sends nothing, with provider keys and bot tokens shown as <hidden> unless --show-secrets is
given. A DELETE also needs --yes.

XO API commands go to one URL: --url, else $XO_URL, else the one xo login saved, else
https://xo.quirq.dev. The core API is under its /api/core/v1.

The API key comes from --api-key - (one line on stdin), $XO_API_KEY, or the key xo login saved,
in that order; the saved key is only ever sent to the URL it was saved with. --api-key KEY also
works but lands in your shell history and the process list. xo sends the key as a bearer token,
never prints it, and never follows a redirect. The spec comes from --spec FILE, $XO_SPEC, or the
copy bundled with xo.

Prints the response as JSON on stdout. Exit 1 on any problem, with one line on stderr saying why.
"""
from __future__ import annotations

import argparse
import difflib
import getpass
import json
import math
import os
import re
import shlex
import sys
from pathlib import Path
from typing import Any, NoReturn
from urllib.parse import quote

from xo import (__version__, attach, commands, github, gitops, names, quirq, selfupdate, services, spacerepo, spec, weblogin,
                workspace)
from xo.client import (CORE_PATH, DEFAULT_TIMEOUT, KEY_ENV, MAYBE_RECEIVED, MIN_SECRET, Client, Login, XoError,
                       api_key, check_key, credentials_path, forget_login, read_key, redact, save_login, saved_login,
                       xo_url)

GLOBAL_DEFAULTS = {"api_key": None, "url": None, "spec": None, "timeout": DEFAULT_TIMEOUT}
# Global options that take a value, so the word after one is never read as the command.
_VALUED = {"--api-key", "--url", "--spec", "--timeout"}
HIDDEN = "<hidden>"
_UNRECOGNIZED = re.compile(r"(unrecognized arguments: )(.*)\Z", re.S)
_ECHOED = re.compile(r"(invalid choice|invalid [\w ]+ value|ignored explicit argument): ('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"|\S+)")
_JOINED = re.compile(r"(--?[A-Za-z0-9][\w-]*)=\S*")


def _secrets(argv: list[str]) -> list[str]:
    """Every --api-key in argv, plus XO's API key from the environment."""
    found = [os.environ.get(KEY_ENV, "").strip()]
    for i, arg in enumerate(argv):
        if arg == "--api-key" and i + 1 < len(argv):
            found.append(argv[i + 1])
        elif arg.startswith("--api-key="):
            found.append(arg.partition("=")[2])
    # Too short to be a key, and replacing it would garble the message.
    return [s for s in found if len(s) >= 6]


def _long_word(word: str) -> tuple[str, str]:
    """A --word as it may be shown, and the value it may hold.

    --name=value shows --name. A known option with text glued on (--api-keyK, --api-key:K) shows
    --api-key<hidden>. Any other word shows only when it is a near miss of a flag xo made
    (--providers_anthropic_api_key), which no key is; else --<hidden>.
    """
    name, _, value = word.partition("=")
    if name in _Parser.flags:
        return name, value
    prefix = max((f for f in _Parser.flags if name.startswith(f)), key=len, default="")
    if prefix:
        return prefix + HIDDEN, word[len(prefix):]
    if re.fullmatch(r"--[A-Za-z0-9_-]+", name) and difflib.get_close_matches(name, _Parser.flags, n=1, cutoff=0.75):
        return name, value
    return "--" + HIDDEN, word[2:]


def _option_name(word: str) -> str:
    """--name=value -> --name (see _long_word); -kVALUE -> -k."""
    if word.startswith("--"):
        return _long_word(word)[0]
    return word[:2]


def _typed_values(argv: list[str]) -> list[str]:
    """Everything in argv that is not an option name: values, joined values, positionals."""
    values = []
    for word in argv:
        if word.startswith("--"):
            values.append(_long_word(word)[1])
        elif word.startswith("-") and len(word) > 2:
            values.append(word[2:])
        elif not word.startswith("-"):
            values.append(word)
    # Very short words are no key, and hiding them would garble the message.
    return sorted({v for v in values if len(v) >= 3}, key=len, reverse=True)


def safe_error(message: str, argv: list[str]) -> str:
    """An argparse error with nothing the user typed as a value: argparse echoes unrecognised
    arguments, bad choices and ignored values, and a key typed in the wrong place (--api_key K,
    --token=K, -kK, a bare K) would land on stderr. Every value in argv is hidden wherever it shows;
    option names stay, so the message still says what was wrong."""
    def unrecognized(m: re.Match) -> str:
        words = [_option_name(w) if w.startswith("-") else HIDDEN for w in m.group(2).split()]
        return m.group(1) + " ".join(words)
    # "(choose from ...)" lists only names xo made: leave it whole, so a typo still shows the real names.
    message, choose, choices = message.rpartition(" (choose from ")
    if not choose:  # no list: rpartition put the whole message last
        message, choices = choices, ""
    message = _UNRECOGNIZED.sub(unrecognized, message)
    message = _ECHOED.sub(lambda m: f"{m.group(1)}: {HIDDEN}", message)
    message = _JOINED.sub(lambda m: f"{m.group(1)}={HIDDEN}", message)
    for value in [*_secrets(argv), *_typed_values(argv)]:
        message = re.sub(r"(?<![\w-])" + re.escape(value) + r"(?![\w-])", HIDDEN, message)
        message = message.replace(value, HIDDEN) if len(value) >= 6 else message
    return message + choose + choices


def _json(data: Any) -> str:
    """JSON for a terminal: json escapes C0 itself; escape DEL and C1 too (only strings hold them)."""
    out = json.dumps(data, indent=2, ensure_ascii=False)
    return re.sub(r"[\x7f-\x9f]", lambda m: f"\\u{ord(m.group()):04x}", out)


class _Parser(argparse.ArgumentParser):
    """argparse echoes what was typed; never let that echo a key. No abbreviations, so a spec flag
    such as --s is never taken for --spec."""

    argv: list[str] = []
    flags: set[str] = set()  # every --option any parser made, so an error can tell a flag from a value

    def add_argument(self, *args: Any, **kwargs: Any) -> argparse.Action:
        action = super().add_argument(*args, **kwargs)
        _Parser.flags.update(s for s in action.option_strings if s.startswith("--"))
        return action

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> NoReturn:
        super().error(safe_error(message, _Parser.argv))

    def _check_value(self, action: argparse.Action, value: Any) -> None:
        if not isinstance(action, _KindOrName):  # a word that is not a KIND may be the NAME (see _KindOrName)
            super()._check_value(action, value)


class _KindOrName(argparse._SubParsersAction):
    """KIND after xo create space's optional NAME. argparse gives a lone word (`xo create space quirq`)
    to KIND, not NAME; one that is not a KIND is the NAME, and the rest is parsed as xo create space's
    own flags."""

    def __call__(self, parser: argparse.ArgumentParser, namespace: argparse.Namespace, values: Any,
                 option_string: str | None = None) -> None:
        if getattr(namespace, "space_name", None) is None and values and values[0] not in self._name_parser_map:
            setattr(namespace, self.dest, None)
            parser.parse_args(values[1:], namespace)
            namespace.space_name = values[0]  # after: parsing the rest sets the empty NAME again
            return
        super().__call__(parser, namespace, values, option_string)


def _pairs(items: list[str] | None, flag: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in items or []:
        name, sep, value = item.partition("=")
        if not sep or not name:
            # Not the word itself: it may be a key typed in the wrong place.
            raise XoError(f"{flag} wants NAME=VALUE; one of them has no name or no =")
        out[name] = value
    return out


def _value(text: str) -> Any:
    """A --field value: JSON when it parses (numbers, true, null, objects), else the plain string."""
    try:
        return json.loads(text, parse_constant=lambda c: text)  # NaN and Infinity stay strings
    except json.JSONDecodeError:
        return text


def _body(args: argparse.Namespace) -> Any:
    body: Any = None
    if args.data is not None:
        raw = args.data
        if raw == "-":
            raw = sys.stdin.read()
        elif raw.startswith("@"):
            try:
                raw = Path(raw[1:]).read_text()
            except OSError as e:
                raise XoError(f"--data @FILE: cannot read the file ({e.strerror})") from None
        try:
            body = json.loads(raw)
        except json.JSONDecodeError as e:
            raise XoError(f"--data is not JSON: {e}") from None
    fields = _pairs(args.field, "--field")
    if fields:
        if body is None:
            body = {}
        if not isinstance(body, dict):
            raise XoError("--field needs --data to be a JSON object")
        for name, value in fields.items():
            body[name] = _value(value)
    return body


def _client(args: argparse.Namespace, *, need_key: bool = True, op: spec.Operation | None = None,
            server: bool = False) -> Client:
    """A client for the API, or for an xo server when the operation is one of its routes; a dry run
    needs no key."""
    readers = [*(["--api-key -"] if args.api_key == "-" else []),
               *(["--data -"] if getattr(args, "data", None) == "-" else []),
               *(f"--{f.flag} -" for f, v in getattr(args, "fields", []) if v == "-" and f.secret)]
    if len(readers) > 1:
        raise XoError(f"{' and '.join(readers)} all read stdin; give only one of them as -, "
                      "and the body with --data @FILE")
    url, key = _target(args, need_key=need_key)
    args.resolved_key = key
    base = url if server or (op is not None and op.server) else url + CORE_PATH
    args.client = Client(base, key, timeout=args.timeout)
    return args.client


def _target(args: argparse.Namespace, *, need_key: bool = True) -> tuple[str, str | None]:
    """The one URL a command talks to, and the key it sends there."""
    try:
        saved, broken = saved_login(), None
    except XoError as e:
        saved, broken = None, e
    url = xo_url(args.url, saved.url if saved else None)
    try:
        return url, api_key(args.api_key, url, saved)
    except XoError:
        if not need_key:
            return url, None
        if broken is not None and not args.api_key and not os.environ.get(KEY_ENV, "").strip():
            raise broken from None  # the saved file is why there is no key
        raise


def _print(client: Client, data: Any, text: str) -> None:
    if data is not None:
        out = _json(data)
    else:
        out = text
    if out:
        print(client.scrub(out))


def _secret_values(body: Any, paths: list[tuple[str, ...]]) -> list[str]:
    """The keys and tokens a body holds at the spec's secret paths."""
    found = []
    for p in paths:
        node = body
        for part in p:
            node = node.get(part) if isinstance(node, dict) else None
        if node not in (None, ""):
            found.append(node if isinstance(node, str) else json.dumps(node))
    return found


def _masked(body: Any, paths: list[tuple[str, ...]]) -> Any:
    """A copy of the body with every key or token at a secret path shown as <hidden>."""
    body = json.loads(json.dumps(body))
    for p in paths:
        node = body
        for part in p[:-1]:
            node = node.get(part) if isinstance(node, dict) else None
        if isinstance(node, dict) and node.get(p[-1]) not in (None, ""):
            node[p[-1]] = HIDDEN
    return body


def _send(client: Client, args: argparse.Namespace, method: str, path: str, *, query: dict,
          body: Any, headers: dict | None = None, op: spec.Operation | None = None,
          paths: list[tuple[str, ...]] | None = None, copies: bool = False) -> int:
    method = method.upper()
    paths = op.secret_paths if op else (paths or [])
    args.secret_values = _secret_values(body, paths)
    show = args.dry_run and getattr(args, "show_secrets", False)
    if not show:
        client.hide(args.secret_values)  # never in a response or an error either
    # TODO(suraj): ask XO for a key scoped to one space, or a way to create a space without
    # storing the caller's key in it; until then xo can only say that it happens.
    copies = (copies or (op is not None and op.copies_key)) and method != "GET"
    if args.dry_run:
        shown = body if show or body is None else _masked(body, paths)
        plan = {"method": method, "url": client.url(path, query), "headers": headers or {}, "body": shown}
        if body is not None:
            client.encode(body)  # the same JSON check a real send makes
        print(client.scrub(_json(plan)))
        if copies:
            print(f"xo: {commands.COPIES_KEY}", file=sys.stderr)
        print("xo: dry run, nothing sent", file=sys.stderr)
        return 0
    if method == "DELETE" and not getattr(args, "yes", False):
        raise XoError(f"DELETE {path} needs --yes (or --dry-run to see the request first)")
    if method != "GET":
        print(f"xo: {method} {spec.clean(client.scrub(client.url(path)))}", file=sys.stderr)
    if copies:
        print(f"xo: {commands.COPIES_KEY}", file=sys.stderr)
    resp = client.request(method, path, query=query, body=body, headers=headers)
    data = _profile(resp.data) if op is not None and op.server and op.op_id == "get_me" else resp.data
    _print(client, data, resp.text)
    return 0


_PROFILE_FIRST = ("username", "imageUrl", "firstName", "lastName", "email", "id", "createdAt")
_BUCKETS = (("publicMetadata", "public_data"), ("privateMetadata", "private_data"))


def _profile(data: Any) -> Any:
    """`xo me`: the xo server's answer as one profile under "xo", its metadata last as public_data
    and private_data. Anything that is not a successful answer is shown as it came."""
    if not (isinstance(data, dict) and data.get("success") is True and isinstance(data.get("data"), dict)):
        return data
    user = data["data"]
    names = [k for k in _PROFILE_FIRST if k in user]
    names += [k for k in user if k not in names and k not in dict(_BUCKETS)]
    profile = {k: user[k] for k in names}
    for name, shown in _BUCKETS:
        if name in user:
            profile[shown] = user[name] if user[name] is not None else {}
    return {"xo": profile}


def _ops(args: argparse.Namespace) -> int:
    ops = spec.operations(spec.load(args.spec))
    if args.filter:
        f = args.filter.lower()
        ops = [o for o in ops if f in o.op_id.lower() or f in o.path.lower()
               or any(f in t.lower() for t in o.tags)]
    if args.json:
        print(_json([{"id": o.op_id, "method": o.method, "path": o.path, "summary": o.summary,
                      "tags": o.tags, "params": [p.__dict__ for p in o.params],
                      "body": o.has_body} for o in ops]))
    else:
        for o in ops:
            print(f"{o.op_id}\t{o.method}\t{spec.clean(o.path)}\t{o.summary}")
    if not ops:
        print("xo: " + ("no operations match" if args.filter else "the spec lists no operations"),
              file=sys.stderr)
        return 1
    return 0


def _call(args: argparse.Namespace) -> int:
    op = spec.find(spec.load(args.spec), args.operation)
    client = _client(args, need_key=not args.dry_run, op=op)
    path, query, headers = spec.build(op, _pairs(args.param, "--param"), label=f"call {op.op_id}")
    body = _body(args)
    if op.body_required and body is None:
        raise XoError(f"{op.op_id} needs a JSON body: --data JSON|@FILE|- or --field KEY=VALUE")
    if body is not None and not op.has_body:
        raise XoError(f"{op.op_id} takes no body")
    return _send(client, args, op.method, path, query=query, body=body, headers=headers, op=op)


def _api(args: argparse.Namespace) -> int:
    client = _client(args, need_key=not args.dry_run)
    try:  # the matching operation, if the spec has one, says which body fields are secrets
        op = spec.match(spec.operations(spec.load_local(args.spec) or {}), args.method, args.path)
    except (XoError, ValueError, TypeError, RecursionError):
        op = None
    return _send(client, args, args.method, args.path, query=_pairs(args.query, "--query"), body=_body(args),
                 op=op)


def _read_secret(flag: commands.Flag) -> str:
    """A key or token given as -: read without echo on a terminal, else one line of stdin."""
    typed = getpass.getpass(f"--{flag.flag}: ") if sys.stdin.isatty() else sys.stdin.readline()
    if not typed.strip():
        raise XoError(f"--{flag.flag} -: read nothing from stdin")
    return typed.strip()


def _set(body: dict, flag: commands.Flag, value: Any, label: str) -> None:
    """Put one field flag's value at its path in the body, with the spec's defaults for its siblings
    (so --providers-anthropic-api-key K also sends "enabled": true)."""
    node = body
    for i, part in enumerate(flag.path[:-1]):
        child = node.setdefault(part, {})
        if not isinstance(child, dict):
            raise XoError(f"{label}: --{flag.flag} needs {'.'.join(flag.path[:i + 1])} to be a JSON object")
        node = child
    node[flag.path[-1]] = value
    for name, default in (flag.defaults or {}).items():
        node.setdefault(name, default)


def _unknown_fields(op: spec.Operation, body: dict, args: argparse.Namespace, label: str) -> None:
    """The server drops a top-level field it does not know, and a space cannot be deleted through
    the API, so a typo in --data or --field would create a space without that setting. `xo api`
    still sends anything."""
    if not op.top_fields:
        return
    for name in body:
        if name in op.top_fields:
            continue
        nested = [f"--{f.flag}" for f in args.flags if f.where == "body" and ".".join(f.path) == name]
        near = nested or [f"{n!r}" for n in difflib.get_close_matches(name, op.top_fields, n=1, cutoff=0.6)]
        shown = repr(spec.clean(name)) if re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", name) else "a name"
        raise XoError(f"{label} has no body field {shown}"
                      + (f"; did you mean {near[0]}?" if near else f"; it takes {', '.join(op.top_fields)}")
                      + " (xo api sends any body as given)")


def _objects(args: argparse.Namespace, body: dict) -> None:
    """A field the spec types as an object must be one: null, [] or text that is not JSON could
    wipe or corrupt what the server stores, so refuse it here."""
    for f in args.flags:
        if f.where != "body" or f.type != "object":
            continue
        node: Any = body
        for part in f.path:
            if not isinstance(node, dict) or part not in node:
                break
            node = node[part]
        else:
            if not isinstance(node, dict):
                raise XoError(f"--{f.flag} must be a JSON object, like '{{\"plan\": \"pro\"}}'")


def _endpoint(args: argparse.Namespace) -> int:
    if _lists_spaces(args):
        if args.dry_run:
            return _send(_client(args, need_key=False, server=True), args, "GET", "/me/spaces", query={}, body=None)
        args.what = "spaces"
        return _list(args)
    client, op, path, query, headers, body = _request(args)
    return _send(client, args, op.method, path, query=query, body=body, headers=headers, op=op)


def _lists_spaces(args: argparse.Namespace) -> bool:
    """`xo spaces` with nothing else: XO's API has no list of spaces, so xo shows the spaces linked to
    your account (as `xo list spaces` does). With --space-id it is GET /spaces/{spaceId} as before."""
    op = args.op
    params, fields = commands.values(args)
    return (op.method == "GET" and op.path == "/spaces/{spaceId}" and not params and not fields
            and getattr(args, "data", None) is None)


def _request(args: argparse.Namespace, *, server: bool = False, preset: dict | None = None) -> tuple:
    """The client, operation, path, query, headers and body an endpoint command's flags make.
    preset: body fields set by the command itself (create space's name), which --data may not change."""
    op = args.op
    label = " ".join([args.command, *(getattr(args, k) for k in ("what", "kind", "action") if getattr(args, k, None))])
    params, args.fields = commands.values(args)
    client = _client(args, need_key=not args.dry_run, op=op, server=server)
    path, query, headers = spec.build(op, params, lambda n: commands.flag_for(args, n), label=label)
    body = _body(args)
    if isinstance(body, dict):
        _unknown_fields(op, body, args, label)
    if args.fields:
        if body is None:
            body = {}
        if not isinstance(body, dict):
            raise XoError(f"{label}: body field flags need --data to be a JSON object")
        for flag, value in args.fields:
            if flag.secret and value == "-":
                value = _read_secret(flag)
            # A string field keeps the text as typed: --prompt true sends "true", not true.
            _set(body, flag, value if flag.type == "string" else _value(value), label)
    if preset:
        if body is None:
            body = {}
        if not isinstance(body, dict):
            raise XoError(f"{label}: --data must be a JSON object")
        for k, v in preset.items():
            if k in body and body[k] != v:
                raise XoError(f"{label}: the body's {k} comes from the command line; leave it out of --data and --field")
            body[k] = v
    if body is None and op.body_required:
        if not op.required_fields:
            raise XoError(f"{label} needs a body: its field flags, --data or --field")
        body = {}
    if isinstance(body, dict):
        missing = [name for name in op.required_fields if name not in body]
        if missing:
            raise XoError(f"{label} needs " + ", ".join(commands.flag_for(args, n, body=True) for n in missing))
        _objects(args, body)
    return client, op, path, query, headers, body


# A space id no space has: XO answers 404 "Space not found" to a working key and 401 to a bad one,
# and nothing is created.
PROBE_SPACE = "00000000-0000-0000-0000-000000000000"


# `xo login NAME` for the XO key: the list's names, and the names before xo-services/2.
KEY_SERVICES = ("xo", "me", "xo-server", "xo-platform")


def _login(args: argparse.Namespace) -> int:
    """Log in to every service in the xo server's list (or the one named), one line each."""
    if args.api_key is not None:
        raise XoError("xo login asks for the key itself; leave out --api-key")
    try:
        saved = saved_login()
    except XoError:
        saved = None  # a file xo cannot use is replaced
    url = xo_url(args.url, saved.url if saved else None)
    listed, notes = services.fetch(url, args.timeout)
    platform = listed["xo"].url
    print(f"xo: services from the xo server at {url}:", file=sys.stderr)
    print(f"xo:   me     {url} (the xo server; your XO key is only sent here)", file=sys.stderr)
    print(f"xo:   xo     {platform} (creates and xo spaces --space-id; your key reaches it through the xo server)",
          file=sys.stderr)
    print(f"xo:   github https://{github.HOST} (gh's own login; xo never sees the token)", file=sys.stderr)
    for note in notes:
        print(f"xo: {spec.clean(note)}", file=sys.stderr)
    last = services.saved_addresses()
    before = dict(last)
    results: list[tuple[str, str | None, str]] = []  # (service, error or None, line)

    def report(name: str, error: str | None, line: str) -> None:
        # Printed as each step ends, so the key's result shows before gh's sign-in starts.
        results.append((name, error, line))
        text = f"failed: {error}" if error else line
        print(f"xo: {name}: {spec.clean(_redacted(text, _Parser.argv, getattr(args, 'resolved_key', None)))}",
              file=sys.stderr, flush=True)
    if args.service in (None, *KEY_SERVICES):
        try:
            report("me", None, _login_xo(args, url, saved))
            last["me"], last["xo"] = url, platform
        except XoError as e:
            report("me", str(e), "")
        else:
            try:
                line = _login_hub(args.client)
                if line:
                    report("hub", None, line)
            except XoError as e:
                report("hub", str(e), "")
    if args.service in (None, "github"):
        if not github.installed():
            report("github", None, f"skipped: the GitHub CLI is not installed ({github.INSTALL})")
        else:
            try:
                report("github", None, github.GhClient(timeout=args.timeout).login(_ask))
            except XoError as e:
                report("github", str(e), "")
    if last != before:
        try:
            services.save_addresses(last)
        except XoError as e:
            print(f"xo: {spec.clean(str(e))}; the next xo login asks again about any changed address",
                  file=sys.stderr)
    if os.environ.get(KEY_ENV, "").strip() and args.service in (None, *KEY_SERVICES):
        print(f"xo: {KEY_ENV} is set in this terminal and is used instead; run unset {KEY_ENV} to use the saved key",
              file=sys.stderr)
    return 1 if any(error for _, error, _ in results) else 0


def _login_xo(args: argparse.Namespace, url: str, saved: Login | None) -> str:
    """The xo key step: reuse a saved key that still works for this URL, else ask for one, check
    it with XO through the server, and save it with the URL."""
    if saved is not None and saved.url == url:
        args.client = Client(url, saved.key, timeout=args.timeout)
        if _key_works(args.client):
            who = _account(args.client)
            return f"already logged in{f' as {who}' if who else ''}; key saved for {url}"
    # A key piped in (printf KEY | xo login) is read as before: a browser sign-in needs someone there.
    browser = None if args.key or not sys.stdin.isatty() else weblogin.settings(url, args.timeout)
    if browser is not None:
        key, made = weblogin.login(url, browser, args.timeout)
        args.resolved_key = check_key(key, "the key the xo server sent")
    else:
        print(f"xo: logging in to {url}; the key will only ever be sent there", file=sys.stderr, flush=True)
        key = read_key()
        if not key:
            raise XoError("no key entered; nothing saved")
        args.resolved_key = check_key(key, "the key entered")
        if not key.startswith("ak_"):
            # A Clerk Secret Key or a provider key pasted by mistake goes nowhere, not even to the server.
            raise XoError("that is not an XO API key (those start with ak_); nothing sent or saved, and it is not shown")
        made = "key"
    args.client = Client(url, key, timeout=args.timeout)
    _check_with_xo(args.client, url)
    who = _account(args.client)
    path = save_login(Login(url, key))
    where = "only you can read it" if os.name != "nt" else "xo cannot limit who reads it on Windows"
    return (f"logged in as {who}" if who else "logged in; the key works with XO") + (
        f"; {made} and URL saved to {path} ({where}); xo logout deletes them")


def _login_hub(client: Client) -> str | None:
    """The hub step: ask the xo server for your hub agent and hand its token to the hub's client, so
    a space's update and sync go through the hub (xo.quirq). A server with no hub (404), or one
    older than the route, leaves spaces on GitHub alone, as before, and nothing is said."""
    try:
        data = client.request("POST", "/me/hub").data
    except XoError as e:
        if ": HTTP 404" not in str(e):
            raise
        quirq.forget()
        return None
    found = data.get("data") if isinstance(data, dict) else None
    if not isinstance(found, dict) or not isinstance(found.get("token"), str) or not found["token"]:
        raise XoError("the xo server did not answer with a hub agent (is it older than this command?)")
    hub = quirq.parse(found.get("server"), found.get("agent"))
    if not quirq.installed():
        quirq.forget()
        return (f"skipped: the xo server works with the quirq hub at {hub.server}, but the hub's client is not "
                "here, so a space's projects push to GitHub as before, and xo create space stops until it is (or "
                "put that space on GitHub with --github); " + quirq.INSTALL)
    quirq.link(hub, found["token"])
    path = quirq.save(hub)
    return (f"agent {hub.agent} on {hub.server}; a space's xo update and xo sync push there, not to GitHub, and "
            f"anyone can read what they push (saved to {path}; the hub's client keeps the token)")


def _key_works(client: Client) -> bool:
    try:
        _check_with_xo(client, client.base, "the saved key")
        return True
    except XoError:
        return False


def _check_with_xo(client: Client, url: str, what: str = "the key") -> None:
    # The check goes through the server to XO and can take a while; say so, so the wait never looks stuck.
    print(f"xo: checking {what} with XO through {url} ...", file=sys.stderr, flush=True)
    try:
        client.request("GET", f"{CORE_PATH}/spaces/{PROBE_SPACE}")
    except XoError as e:
        # XO's own answer for a working key (the quickstart's check). Anything else, the server's
        # bare "Not found" included (one that does not pass the core API on), saves nothing.
        if not str(e).endswith(f"{PROBE_SPACE}: HTTP 404: Space not found"):
            if str(e).endswith(": HTTP 404: Not found"):  # the server's own 404, not XO's
                raise XoError(f"{e}; the xo server at {url} does not pass the core API on (is it up to date?); "
                              "nothing saved") from None
            raise XoError(f"{e}; nothing saved") from None


def _projects(args: argparse.Namespace) -> int:
    """`xo projects`: the list in your private metadata. `xo projects add NAME`: the server adds
    NAME to it; xo sends only the name, never metadata, and the server changes nothing else."""
    client = _client(args, server=True)
    if args.action == "add":
        print(f"xo: POST {spec.clean(client.scrub(client.url('/me/projects')))}", file=sys.stderr)
        data = client.request("POST", "/me/projects", body={"name": args.name}).data
    else:
        data = client.request("GET", "/me/projects").data
    projects = data.get("data", {}).get("projects") if isinstance(data, dict) and isinstance(data.get("data"), dict) \
        else None
    if projects is None:
        raise XoError("the xo server did not answer with a projects list (is it older than xo projects?)")
    print(client.scrub(_json(_shown_projects(projects))))
    return 0


def _answer(data: Any, field: str, what: str) -> Any:
    found = data.get("data", {}).get(field) if isinstance(data, dict) and isinstance(data.get("data"), dict) else None
    if found is None:
        raise XoError(f"the xo server did not answer with {what} (is it older than this command?)")
    return found


def _post_server(client: Client, path: str, body: dict) -> Any:
    print(f"xo: POST {spec.clean(client.scrub(client.url(path)))}", file=sys.stderr)
    return client.request("POST", path, body=body).data


def _create_project(args: argparse.Namespace) -> int:
    """`xo create project NAME [URL]`: the server adds the project to your projects, then its folder
    is made here. A GitHub project is recorded as OWNER/REPO, called by REPO and cloned into ./REPO;
    any other name gets an empty repository, and can get its repo later with `xo connect
    NAME --repo URL`. NAME and URL may both be given only when they name the same
    repository (NAME as REPO or OWNER/REPO)."""
    name = _project_target(args.target.strip())
    if args.repo is not None:
        repo = _project_target(args.repo.strip())
        if not names.is_github(repo):
            raise XoError("a project URL must be https://github.com/OWNER/REPO")
        if name.casefold() not in (repo.casefold(), names.folder(repo).casefold()):
            raise XoError(f"a project with a repo is called after it ({names.folder(repo)}): run xo create project "
                          f"{gitops.GITHUB}/{repo}, or keep {name} without one and add it later with xo connect "
                          f"{shlex.quote(name)} --repo {gitops.GITHUB}/{repo}")
        name = repo
    if not names.is_github(name) and (Path(name).exists() or Path(name).is_symlink()):
        raise XoError(f"./{name} already exists here; nothing was changed")
    client = _client(args, server=True)
    known = _answer(client.request("GET", "/me/projects").data, "projects", "a projects list")
    if not isinstance(known, list):
        raise XoError("the xo server's projects list is not a list")
    # Its folder among your projects with it added: ./REPO, or ./OWNER/REPO when another is called REPO.
    dest = Path(names.folder(name, [*known, name]))
    if dest.exists() or dest.is_symlink():
        raise XoError(f"./{dest} already exists here; nothing was changed")
    projects = _answer(_post_server(client, "/me/projects", {"name": name}), "projects", "a projects list")
    try:
        gitops.clone(name, dest) if names.is_github(name) else gitops.init(dest)
    except XoError as e:
        raise XoError(f"{name} is in your projects, but its folder was not made: {e}") from None
    how = f"cloned {gitops.GITHUB}/{name}" if names.is_github(name) else "an empty git repository"
    print(f"xo: ./{dest}: {how}", file=sys.stderr)
    if isinstance(projects, list) and names.named(projects, names.short(name)) != [name]:
        print(f"xo: another of your projects is called {names.short(name)}; call this one {name} in xo commands",
              file=sys.stderr)
    print(client.scrub(_json(_shown_projects(projects))))
    return 0


def _shown_projects(projects: Any) -> Any:
    """Your projects as xo shows them: each one's name, and a GitHub project's owner beside it
    ({"name": "headscale", "owner": "juanfont"}). Two with one name are called OWNER/NAME."""
    if not isinstance(projects, list):
        return projects
    out = []
    for p in projects:
        if not isinstance(p, str) or not names.is_github(p):
            out.append({"name": p})
            continue
        owner, _, repo = p.partition("/")
        out.append({"name": repo, "owner": owner})
    return out


def _project_target(text: str) -> str:
    """A project's name from what was typed: a GitHub URL becomes OWNER/REPO."""
    name = names.from_github_url(text) if text.startswith(("https:", "http:", "git@", "ssh:")) else text
    if name is None:
        raise XoError("a project URL must be https://github.com/OWNER/REPO")
    if not names.project_ok(name):
        raise XoError(names.PROJECT_RULE)
    return name


def _create_space(args: argparse.Namespace) -> int:
    """`xo create space NAME KIND [flags]`: the body KIND's create takes, with NAME as the space's
    name on XO too, sent to the xo server, which creates the space through XO with your key and
    records it in your spaces as NAME. With no KIND, see _create_local_space."""
    if getattr(args, "kind", None) is None:
        return _create_local_space(args)
    if getattr(args, "github", False):
        raise XoError(f"--github is for a folder space (xo create space [NAME] --github); a {args.kind} space is "
                      "made on XO, so leave it out")
    if args.space_name is None:
        raise XoError(f"{args.kind} is a kind of space, not a name: name it first, xo create space NAME {args.kind}")
    if not names.xo_name_ok(args.space_name):
        raise XoError(names.XO_NAME_RULE)
    name = args.space_name.lower()
    if name != args.space_name:
        # XO keeps space names in lowercase; record the name XO will show.
        print(f"xo: XO names spaces in lowercase, so this space is {name}", file=sys.stderr)
    client, op, _, _, _, body = _request(args, server=True, preset={"name": name})
    wrapped = {"kind": op.path.strip("/"), "name": name, "body": body if body is not None else {}}
    return _send(client, args, "POST", "/me/spaces", query={}, body=wrapped,
                 paths=[("body", *p) for p in op.secret_paths], copies=op.copies_key)


def _create_local_space(args: argparse.Namespace) -> int:
    """`xo create space [NAME]`: a folder becomes a space, a git repository with one branch per git
    repository in it, pushed to the quirq hub xo login found, and to GitHub only with --github (or
    --owner); with no hub, or for a space already on GitHub, it stops and says so (see xo/spacerepo.py). With no NAME it is this folder, named
    after itself (or the name its space already has); with NAME it is ./NAME. A .git already there is
    attached to. It asks first, showing every repository; then the space is recorded in your spaces too."""
    if args.space_name is None:
        here = Path(".")
        given = spacerepo.existing_name(here) or Path.cwd().name
        if not names.space_ok(given) or given.lower().endswith(".git"):
            raise XoError(f"this folder's name, {given}, is not a space name ({names.SPACE_RULE}); rename the "
                          "folder, or run xo create space NAME in the folder above it")
    else:
        given = args.space_name
        if not names.space_ok(given) or given.lower().endswith(".git"):
            raise XoError(names.SPACE_RULE)
        here = Path(given)
    name = given.lower()
    if name in names.SPACE_KINDS or name in ("new", "create"):
        raise XoError(f"{name} is a kind of space, not a name: name it first, xo create space NAME {name}"
                      if name in names.SPACE_KINDS else f"a space can't be called {name}")
    if name != given:
        print(f"xo: space names are lowercase, as on XO and GitHub, so this space is {name}", file=sys.stderr)
    if args.space_name is not None and not here.is_dir():
        if here.exists() or here.is_symlink():
            raise XoError(f"./{given} is a file, not a folder; xo create space NAME makes the folder ./NAME a space")
        if name == (spacerepo.existing_name(Path(".")) or "").lower():
            raise XoError(f"there is no folder ./{given} here, and this folder is already space {name}: run xo create "
                          "space with no NAME to update it")
        # Otherwise spacerepo.create makes ./NAME, and takes it away again if you say no or anything stops.
    hub, was = quirq.settings(), spacerepo.published(here)
    if args.github or args.owner is not None:
        hub = None  # --github (or --owner) says GitHub; nothing else ever does
    elif "github" in was:
        raise XoError(f"space {name} is on github.com/{was['github']}, and xo create space puts a space on the quirq "
                      "hub unless you say GitHub: run it with --github to update it there")
    elif hub is None:
        raise XoError("xo create space puts the space on the quirq hub, and xo login found none: "
                      + quirq.INSTALL + " (or put the space on GitHub with --github)")
    quirq.ready(hub)
    origin = None if hub else spacerepo.attached_origin(here)
    owner, repo = args.owner, None
    if owner is None and "/" in was.get("github", ""):
        owner = was["github"].split("/")[0]  # the GitHub owner it was put under
    if hub is not None:
        pass  # ./.git's origin, if any, is yours and left as it is
    elif origin is not None:
        if owner is not None and owner.casefold() != origin[0].casefold():
            raise XoError(f"{here.resolve()}/.git's origin is github.com/{origin[0]}/{origin[1]}, not one of "
                          f"{owner}'s; leave out --owner, or point origin elsewhere")
        owner, repo = origin
        if repo != name:
            print(f"xo: the space {name} goes on github.com/{owner}/{repo}, ./.git's origin", file=sys.stderr)
    elif owner is None:
        owner = github.GhClient(timeout=args.timeout).logged_in_as() if github.installed() else None
        if owner is None:
            raise XoError("xo needs your GitHub login for the space's repository: run xo login github, or say "
                          "whose it is with --owner OWNER")
    elif not names.github_owner_ok(owner):
        raise XoError("--owner is a GitHub user or organization name")
    made = spacerepo.create(here, name, owner, ask=lambda q: args.yes or _ask(q), wait=_wait, repo=repo, hub=hub,
                            typed=_typed)
    if made.get("pushed"):  # only a space that is pushed goes in your spaces (xo has no delete)
        try:
            client = _client(args, server=True)
            _post_server(client, "/me/spaces/connect", {"name": name})
        except XoError as e:
            if "already have a space named" not in str(e):
                print(f"xo: space {name} was not added to your spaces ({e}); xo connect space:{name} adds it",
                      file=sys.stderr)
    else:
        print(f"xo: space {name} goes in your spaces once it is pushed", file=sys.stderr)
    print(_json(made))
    return 0


def _wait(question: str) -> bool:
    """Enter (or y) at a terminal goes on, anything else stops; without a terminal xo stops here."""
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        return False
    print(f"xo: {question} ", end="", file=sys.stderr, flush=True)
    try:
        return sys.stdin.readline().strip().lower() in ("", "y", "yes")
    except (EOFError, KeyboardInterrupt):
        return False


def _moved(kind: str) -> str:
    """What replaced `xo KIND`, the create before `xo create space`."""
    return (f"xo {kind} is now xo create space NAME {kind} [flags]; NAME is the space's name on XO and in "
            "your spaces, so leave out --name")


def _connect(args: argparse.Namespace) -> int:
    """`xo connect PROJECT SPACE [--ref R]`, `xo connect PROJECT --repo URL` or `xo connect SPACE [--id ID]`.
    Names need no project: or space: in front (see _connect_kinds); with one, xo takes it as written.
    PROJECT may be a GitHub URL, and one not in your projects yet is added first (_add_then_connect)."""
    args.first, args.second = _url_named(args.first), _url_named(args.second)
    said = any(t is not None and _tagged(t)[0] == "project" for t in (args.first, args.second))
    (kind, value), second = _tagged(args.first), args.second
    client, projects = None, None
    if kind is None:
        client = _client(args, server=True)
        kind, value, second, projects = _connect_kinds(args, client, value)
    elif kind == "space" and second is not None and _tagged(second)[0] in (None, "project"):
        kind, value, second = "project", _tagged(second)[1], f"space:{value}"  # space:S P, the other way round
    if kind == "project" and args.repo is not None:
        if second is not None or args.ref is not None or args.id is not None:
            raise XoError("give a project its repo with: xo connect NAME --repo https://github.com/OWNER/REPO")
        if not names.project_ok(value) or names.is_github(value):
            raise XoError(f"{value} already names a repo" if names.project_ok(value) else names.PROJECT_RULE)
        repo = _project_target(args.repo.strip())
        if not names.is_github(repo):
            raise XoError("a project URL must be https://github.com/OWNER/REPO")
        client = client or _client(args, server=True)
        data = _post_server(client, "/me/projects/connect", {"name": value, "repo": repo})
        projects = _answer(data, "projects", "a projects list")
        _local_repo(Path(value), repo, projects)
        print(client.scrub(_json(_shown_projects(projects))))
        return 0
    if kind == "project":
        where, space = _tagged(second) if second is not None else ("space", "")
        if where not in (None, "space") or not space or args.id is not None:
            raise XoError("connect a project with: xo connect PROJECT SPACE [--ref REF]")
        if not names.project_ok(value):
            raise XoError(names.PROJECT_RULE)
        if not names.space_ok(space):
            raise XoError(names.SPACE_RULE)
        if args.ref is not None and not names.ref_ok(args.ref):
            raise XoError(names.REF_RULE)
        client = client or _client(args, server=True)
        value = _which(client, value, projects, new_ok=True, said=said)
        body = {"project": value, **({"ref": args.ref} if args.ref is not None else {})}
        path = f"/me/spaces/{quote(space, safe='')}/projects"
        try:
            data = _post_server(client, path, body)
        except XoError as e:
            if "You have no space named" in str(e):
                raise XoError(f"{e}; {_make_space_hint(space)}") from None
            if "is not in your projects" not in str(e):
                raise
            # The server looks for the space first, so it is there: add the project, then put it in.
            data = _add_then_connect(client, value, space, path, body)
    elif kind == "space":
        if second is not None or args.ref is not None or args.repo is not None:
            raise XoError("make a space entry with: xo connect SPACE [--id XO_SPACE_ID]")
        if not names.space_ok(value):
            raise XoError(names.SPACE_RULE)
        if args.id is not None and not names.SPACE_ID.fullmatch(args.id):
            raise XoError("a space id is letters, digits, _ or -")
        client = client or _client(args, server=True)
        data = _post_server(client, "/me/spaces/connect",
                            {"name": value, **({"id": args.id} if args.id is not None else {})})
    else:
        raise XoError("connect what? xo connect PROJECT SPACE, xo connect PROJECT --repo URL, or xo connect SPACE "
                      "[--id ID]")
    print(client.scrub(_json(_answer(data, "space", "a space"))))
    return 0


def _url_named(text: str | None) -> str | None:
    """A GitHub URL given to xo connect as project:OWNER/REPO, so it is never read as a kind."""
    if text is None or not text.startswith(("https:", "http:", "git@", "ssh:")):
        return text
    return f"project:{_project_target(text.strip())}"


def _add_then_connect(client: Client, project: str, space: str, path: str, body: dict) -> Any:
    """xo connect PROJECT SPACE for a project not in your projects yet: add it, as xo create project
    does (without making its folder here: xo install does that), then put it in the space. An
    OWNER/REPO that differs only in case from one of yours is that one: nothing is added."""
    if names.is_github(project):
        known = _answer(client.request("GET", "/me/projects").data, "projects", "a projects list")
        same = [p for p in known if isinstance(p, str) and p.casefold() == project.casefold()] \
            if isinstance(known, list) else []
        if same:
            return _post_server(client, path, {**body, "project": same[0]})
    _post_server(client, "/me/projects", {"name": project})
    how = f"{gitops.GITHUB}/{project}" if names.is_github(project) else (
        f"no repo; give it one with xo connect {shlex.quote(project)} --repo https://github.com/OWNER/REPO")
    print(f"xo: {project} was not in your projects, so xo added it ({how})", file=sys.stderr)
    try:
        return _post_server(client, path, body)
    except XoError as e:
        maybe = "maybe " if MAYBE_RECEIVED in str(e) else ""
        raise XoError(f"{project} is in your projects now, but {maybe}not in {space}: {e}") from None


def _tagged(text: str) -> tuple[str | None, str]:
    """A connect argument as (kind, name): project:P or space:S as written, a bare name as (None, name).
    Any other word before a colon is an unknown kind, which _connect refuses."""
    kind, colon, value = text.partition(":")
    if not colon:
        return None, text
    return kind, value


def _connect_kinds(args: argparse.Namespace, client: Client, name: str) -> tuple[str, str, str | None, list | None]:
    """What a bare first name is, from what is typed and your projects list:
    - with --repo, a project (only a project takes a repo);
    - with a second name, a project and the space it goes in, in either order: the project is the
      name in your projects, so xo connect test2 headscale also puts headscale in test2. When both
      names are your projects, your spaces decide: the one order whose space exists, else refused;
      when neither is, the same (see _new_order), and xo connect adds the project;
    - alone, a new space entry, unless it is one of your projects (space:NAME makes that entry anyway).
    Returns (kind, name, second, projects): the projects list when it was read, so it is read once.
    A list that cannot be read stops the command: nothing is guessed and nothing is sent."""
    second = args.second
    if args.repo is not None:
        return "project", name, second, None
    if second is not None and _tagged(second)[0] == "project":
        return "project", _tagged(second)[1], f"space:{name}", None  # S project:P, the other way round
    if second is not None and _tagged(second)[0] is not None:
        return "project", name, second, None
    if second is None and not names.space_ok(name):
        if names.project_ok(name):
            raise XoError(f"{name} looks like a project: put it in a space with xo connect {shlex.quote(name)} SPACE")
        return "space", name, None, None  # _connect refuses the name before anything is sent
    projects = _answer(client.request("GET", "/me/projects").data, "projects", "a projects list")
    if not isinstance(projects, list) or not all(isinstance(p, str) for p in projects):
        raise XoError("the xo server's projects list is not a list of names")
    if second is not None:
        first_is, second_is = bool(names.named(projects, name)), bool(names.named(projects, second))
        if not first_is and second_is:
            return "project", second, name, projects
        if first_is and second_is and name.casefold() != second.casefold():
            name, second = _which_order(client, name, second)
        if not first_is and not second_is:
            name, second = _new_order(client, name, second, projects)
        return "project", name, second, projects
    if names.named(projects, name):
        raise XoError(f"{name} is one of your projects: put it in a space with xo connect {shlex.quote(name)} SPACE, "
                      f"or make a space entry of that name with xo connect space:{name}")
    return "space", name, None, projects


def _which_order(client: Client, a: str, b: str) -> tuple[str, str]:
    """Both names are your projects: (project, space) is the one order whose space is one of yours."""
    spaces = _answer(client.request("GET", "/me/spaces").data, "spaces", "a spaces list")
    if not isinstance(spaces, list) or not all(isinstance(sp, dict) and isinstance(sp.get("name"), str)
                                               for sp in spaces):
        raise XoError("the xo server's spaces list is not a list of spaces")
    have = {sp["name"].casefold() for sp in spaces}
    fits = [(p, sp) for p, sp in ((a, b), (b, a)) if sp.casefold() in have]
    if len(fits) == 1:
        return fits[0]
    if fits:
        raise XoError(f"{a} and {b} are both your projects and both spaces: say which with xo connect "
                      f"project:P space:S")
    raise XoError(f"{a} and {b} are both your projects and neither is a space: make the space first with xo "
                  f"connect space:NAME, then xo connect PROJECT NAME")


def _new_order(client: Client, a: str, b: str, projects: list) -> tuple[str, str]:
    """Neither name is your project, so xo connect adds one: (project, space) is the order whose
    space is one of yours, so xo connect dev "my notes" adds my notes too. The other way round only
    for a project name that could not be a space: xo connect notes dev, with notes a space and no dev,
    may mean a new project notes for a space dev that is missing, so it is refused, not guessed. With
    neither a space, the first is the project, and the server says the space is missing before
    anything is added. The refusal names a project of yours that a plain b is close to first, since
    its project:B form adds b without asking again; an OWNER/REPO b is never a typo (as in _which)."""
    spaces = _answer(client.request("GET", "/me/spaces").data, "spaces", "a spaces list")
    if not isinstance(spaces, list) or not all(isinstance(sp, dict) and isinstance(sp.get("name"), str)
                                               for sp in spaces):
        raise XoError("the xo server's spaces list is not a list of spaces")
    have = {sp["name"].casefold() for sp in spaces}
    if a.casefold() in have and b.casefold() in have and a.casefold() != b.casefold():
        raise XoError(f"{a} and {b} are both spaces: say which project goes in which with xo connect "
                      f"project:P space:S")
    if a.casefold() in have and b.casefold() not in have:
        near = None if names.is_github(b) else _near(projects, b)
        if near is not None:
            raise XoError(f"{b} is not in your projects; did you mean {near}? xo connect {shlex.quote(near)} "
                          f"{shlex.quote(a)} puts it in {a}. To add {b} as a new project, say xo connect "
                          f"{shlex.quote('project:' + b)} space:{a}")
        if names.space_ok(b):
            raise XoError(f"{a} is one of your spaces and {b} is in neither your projects nor your spaces: to add "
                          f"{b} to {a}, say xo connect project:{b} space:{a}; for a space {b}, "
                          f"{_make_space_hint(b)}")
        return b, a
    return a, b


def _make_space_hint(space: str) -> str:
    """How to make a space that is not in your spaces yet. xo connect space:S always can; xo create
    space S only for a name it takes (no kind word, new or create, and no ./S here), with a KIND only
    for a name XO takes."""
    hint = f"make it with xo connect space:{space} (an entry only)"
    name = space.lower()
    if name in names.SPACE_KINDS or name in ("new", "create") or os.path.lexists(name):
        return hint
    return hint + f" or xo create space {name}" + (" [KIND]" if names.xo_name_ok(name) else "")


def _which(client: Client, typed: str, projects: list | None = None, new_ok: bool = False,
           said: bool = False) -> str:
    """The project a typed name means: OWNER/REPO as it is, a plain name looked up in your projects
    (a GitHub project is called by its repo's name). projects: the list when it was already read.
    new_ok: a plain name none of your projects has is a new project of that name (xo connect adds it),
    unless it is close to one of yours (a typo, most likely: xo has no delete) and was not said as
    project:NAME."""
    if names.is_github(typed):
        return typed
    if projects is None:
        projects = _answer(client.request("GET", "/me/projects").data, "projects", "a projects list")
    if new_ok and isinstance(projects, list) and not names.named(projects, typed):
        near = None if said else _near(projects, typed)
        if near is not None:
            raise XoError(f"{typed} is not in your projects; did you mean {near}? To add {typed} as a new project, "
                          f"say xo connect {shlex.quote('project:' + typed)} SPACE")
        return typed
    return workspace.resolve(projects, typed)


def _near(projects: list, typed: str) -> str | None:
    """The name of one of your projects a new plain name is close to, or None."""
    called = {names.short(p).casefold(): names.short(p) for p in projects if isinstance(p, str)}
    near = difflib.get_close_matches(typed.casefold(), list(called), n=1, cutoff=0.8)
    return called[near[0]] if near else None


def _local_repo(dest: Path, repo: str, projects: Any) -> None:
    """After the project is recorded as OWNER/REPO: point its folder here, if any, at the repo, and move
    it to ./REPO (./OWNER/REPO when another project is called REPO), where xo install and xo sync look
    for it."""
    if not dest.is_dir():
        print(f"xo: ./{dest} is not here; xo install project:{repo} clones it", file=sys.stderr)
        return
    try:
        print(f"xo: ./{dest}: {gitops.set_origin(dest, repo)}", file=sys.stderr)
    except XoError as e:
        print(f"xo: ./{dest} was left as it is and not moved: {e}", file=sys.stderr)
        return
    target = Path(names.folder(repo, projects if isinstance(projects, list) else []))
    if str(target) == str(dest):
        return  # already called after its repo
    taken = (target.exists() or target.is_symlink()) and not (target.exists() and os.path.samefile(dest, target))
    if taken:
        print(f"xo: ./{target} already exists, so ./{dest} was not moved there; move it yourself", file=sys.stderr)
        return
    holder = next((p for p in target.parents if p != Path(".") and (p / ".git").exists()), None)
    if holder is not None:
        print(f"xo: ./{holder} is a git checkout, so ./{dest} was not moved into it at ./{target}; move it yourself",
              file=sys.stderr)
        return
    if str(target).casefold() == str(dest).casefold():
        # Only the case differs: move through another name, which works on a filesystem that ignores case.
        step = dest.with_name(f"{dest.name}.xo-moving")
        if step.exists() or step.is_symlink():
            print(f"xo: ./{step} already exists, so ./{dest} was not renamed ./{target}; rename it yourself",
                  file=sys.stderr)
            return
        try:
            dest.rename(step)
        except OSError as e:
            print(f"xo: ./{dest} could not be renamed ./{target} ({e.strerror or type(e).__name__}); rename it "
                  "yourself", file=sys.stderr)
            return
        try:
            step.rename(target)
        except OSError as e:
            why = e.strerror or type(e).__name__
            try:
                step.rename(dest)
            except OSError:
                print(f"xo: ./{dest} could not be renamed ./{target} ({why}), and is now ./{step}; rename it "
                      "yourself", file=sys.stderr)
                return
            print(f"xo: ./{dest} could not be renamed ./{target} ({why}); rename it yourself", file=sys.stderr)
            return
        print(f"xo: ./{dest} renamed ./{target}", file=sys.stderr)
        return
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        dest.rename(target)
    except OSError as e:
        # The project is already renamed; only the folder stayed where it was.
        print(f"xo: ./{dest} could not be moved to ./{target} ({e.strerror or type(e).__name__}); move it yourself",
              file=sys.stderr)
        return
    print(f"xo: ./{dest} moved to ./{target}", file=sys.stderr)


def _workspace(args: argparse.Namespace) -> int:
    """`xo install | update | sync project:P | space:S` (see xo/workspace.py)."""
    kind, name = workspace.target(args.target)
    client = _client(args, server=True)  # a project too: its name is looked up in your projects
    result = getattr(workspace, args.command)(client, kind, name)
    print(client.scrub(_json(result)))
    return 0


def _share(args: argparse.Namespace) -> int:
    """`xo share space:S|project:P USERNAME`: an invite in that user's `shared`, which they
    accept or reject. The xo server writes it; the invite holds the space's name and projects."""
    kind, name = workspace.target(args.target)
    client = _client(args, server=True)
    if kind == "project":
        name = _which(client, name)
        if not names.is_github(name):
            raise XoError("only a GitHub project can be shared: nobody else could install a local one")
    data = _post_server(client, "/me/share", {"item": f"{kind}:{name}", "to": args.username})
    shared = _answer(data, "shared", "the invite")
    print(client.scrub(_json(shared)))
    # The server answers with the name as stored (its casing); take it only when it is the same
    # item, so nothing the server says can add lines to a message the sender is told to forward.
    said = shared.get("item") if isinstance(shared, dict) else None
    s_kind, _, s_name = said.partition(":") if isinstance(said, str) else ("", "", "")
    valid = names.space_ok(s_name) if kind == "space" else names.project_ok(s_name)
    shown = s_name if s_kind == kind and valid and s_name.casefold() == name.casefold() else name
    for line in _invite_note(kind, shown, args.username):
        print(client.scrub("".join(c for c in line if c.isprintable())), file=sys.stderr)
    return 0


# What `xo share` tells you to send the person you invited, who may not have xo yet.
INSTALL_LINE = "pipx install git+https://github.com/quirq-ai/xo"
QUICKSTART_URL = "https://github.com/quirq-ai/xo/blob/main/docs/quickstart.md"


def _invite_note(kind: str, name: str, to: str) -> list[str]:
    """The lines `xo share` prints on stderr after an invite: a message to forward to its recipient,
    with xo's install line, the quickstart link and the commands that take the invite."""
    take = (["xo accept ID  # or --as NEW_NAME if you already have a space called " + name,
             f"xo install space:{name}  # its GitHub projects, in ./{name} (or the NEW_NAME you gave)"]
            if kind == "space" else
            ["xo connect SPACE  # only if you have no space yet: makes an empty one called SPACE",
             "xo accept ID --space SPACE  # into that space", "xo install space:SPACE"])
    return [
        f"xo: invited {to}. The invite waits in their xo list shared; send them this, so they can take it:",
        "",
        f"  I shared my xo {kind} {name} with you. To get it (Python 3.11 or newer and pipx):",
        f"    {INSTALL_LINE}",
        f"    (or follow {QUICKSTART_URL})",
        "    xo login",
        "    xo list shared  # shows the invite's ID",
        *(f"    {line}" for line in take),
    ]


def _sender_note(invite: dict) -> str:
    """What else the accept prompt says about who sent an invite."""
    if invite.get("senderGone"):
        return " (account gone)"
    if invite.get("senderUnchecked"):
        return " (name not checked)"
    return f" (shared as {invite['sharedAs']})" if invite.get("sharedAs") else ""


def _invite(args: argparse.Namespace) -> int:
    """`xo accept ID [--as NAME | --space S [--ref R]] [--yes]` or `xo reject ID`: answer an invite
    in your `shared`, by the id `xo list shared` shows. accept first shows what it will add and asks:
    a shared space becomes a space of your own, a shared project goes into your space S."""
    if not re.fullmatch(r"[0-9a-f]{16}", args.id):
        raise XoError("an invite id is the 16 characters xo list shared shows")
    as_name, into, ref = (getattr(args, k, None) for k in ("as_name", "space", "ref"))
    if as_name is not None and not names.space_ok(as_name):
        raise XoError("--as names the space you accept it as: " + names.SPACE_RULE)
    if into is not None and not names.space_ok(into):
        raise XoError("--space names one of your spaces: " + names.SPACE_RULE)
    if ref is not None and not names.ref_ok(ref):
        raise XoError("--ref: " + names.REF_RULE)
    client = _client(args, server=True)
    body = {"id": args.id, **{k: v for k, v in (("as", as_name), ("space", into), ("ref", ref)) if v is not None}}
    if args.command == "accept":
        invites = _answer(client.request("GET", "/me/shared").data, "shared", "your invites")
        found = [e for e in invites if isinstance(e, dict) and e.get("id") == args.id]
        if not found:
            raise XoError(f"you have no invite {args.id} (xo list shared shows them)")
        invite = found[0]
        kind, _, name = str(invite.get("item", "")).partition(":")
        if kind == "space" and (into is not None or ref is not None):
            raise XoError(f"invite {args.id} is a space: it becomes a space of your own (rename it with --as); "
                          "--space and --ref are for a shared project")
        if kind != "space" and as_name is not None:
            raise XoError(f"invite {args.id} is a project: put it in one of your spaces with --space NAME")
        if kind != "space" and into is None:
            raise XoError(f"invite {args.id} is a project: say which of your spaces it goes in with --space NAME")
        refs = [f"{p}@{r}" for e in invite.get("projects") or [] if isinstance(e, dict) for p, r in e.items()]
        what = (f"space {as_name or name} with " + (", ".join(refs) if refs else "no projects")
                if kind == "space" else f"project {name}@{ref or 'main'} into your space {into}")
        # Names and refs are checked by the server; drop anything unprintable all the same, since
        # someone else wrote them and they go to a terminal.
        line = "".join(c for c in client.scrub(f"from {invite.get('from')}{_sender_note(invite)}: accept {what}?")
                       if c.isprintable())
        if not args.yes and not _ask(line):
            raise XoError("not accepted (answer y at a terminal, or pass --yes)")
    data = _post_server(client, f"/me/shared/{args.command}", body)
    print(client.scrub(_json(_answer(data, "accepted" if args.command == "accept" else "rejected", "an answer"))))
    return 0


def _list(args: argparse.Namespace) -> int:
    """`xo list projects | spaces | shared`: that list in your private metadata. `xo list` alone: your
    projects and your spaces, as {"projects": [...], "spaces": [...]}."""
    client = _client(args, server=True)
    if args.what is None:
        both = {what: _answer(client.request("GET", f"/me/{what}").data, what, f"a {what} list")
                for what in ("projects", "spaces")}
        print(client.scrub(_json({"projects": _shown_projects(both["projects"]), "spaces": both["spaces"]})))
        return 0
    found = _answer(client.request("GET", f"/me/{args.what}").data, args.what, f"a {args.what} list")
    print(client.scrub(_json(_shown_projects(found) if args.what == "projects" else found)))
    return 0


def _account(client: Client) -> str | None:
    """Whose key it is, from the xo server's /me, or None when the server cannot say."""
    try:
        data = client.request("GET", "/me").data
    except XoError:
        return None  # the key works with XO; the server's Clerk may not know it (development keys)
    user = data.get("data") if isinstance(data, dict) else None
    if not isinstance(user, dict):
        return None
    name = user.get("username") or " ".join(str(user.get(k)) for k in ("firstName", "lastName") if user.get(k))
    # Redact before cutting it short, so a cut can never leave part of the key showing.
    shown = client.scrub(" ".join(f"{name or ''} ({user.get('id') or 'no id'})".split()))
    return spec.clean(shown)[:120]


def _logout(args: argparse.Namespace) -> int:
    """Delete the saved key and addresses; log gh out of github.com if you say so."""
    # The XO key goes first, whatever else is wrong.
    path = forget_login()
    print(f"xo: me: deleted {path}" if path else f"xo: me: no saved key at {credentials_path()}",
          file=sys.stderr)
    services.forget_addresses()
    hub = quirq.forget()
    if hub:
        print(f"xo: hub: deleted {hub}; spaces use GitHub alone again (the hub's client keeps its own login: "
              f"{quirq.CLIENT} auth logout)", file=sys.stderr)
    if os.environ.get(KEY_ENV, "").strip():
        print(f"xo: {KEY_ENV} is still set in this terminal; run unset {KEY_ENV} to clear it", file=sys.stderr)
    failed = 0
    if github.installed():
        try:
            print(f"xo: github: {spec.clean(github.GhClient(timeout=args.timeout).logout(_ask))}", file=sys.stderr)
        except XoError as e:
            print(f"xo: github: failed: {spec.clean(str(e))}", file=sys.stderr)
            failed = 1
    return failed


def _status(args: argparse.Namespace) -> int:
    """Each service, its address, and whether you are logged in. Never a key. Only the GitHub CLI
    is asked anything: who it is logged in as on github.com (up to two gh calls, one of them to
    GitHub)."""
    try:
        saved = saved_login()
        problem = None
    except XoError as e:
        saved, problem = None, str(e)
    last = services.saved_addresses()
    url = xo_url(args.url, saved.url if saved else None)
    if os.environ.get(KEY_ENV, "").strip():
        state = f"{KEY_ENV} is set in this terminal and is used"
    elif problem:
        state = f"the saved key cannot be used: {problem}"
    elif saved and saved.url == url:
        state = "key saved by xo login"
    elif saved:
        state = f"not logged in here; the saved key is for {saved.url}"
    else:
        state = "not logged in; run xo login"
    platform = last.get("xo") or services.builtin()["xo"].url
    gh_state = (github.GhClient(timeout=args.timeout).status() if github.installed()
                else "the GitHub CLI is not installed")
    rows = [("me", url, state), ("xo", platform, "uses the same key, through the xo server (me)"),
            ("github", f"https://{github.HOST}", gh_state)]
    hub = quirq.settings()
    if hub is not None:
        rows.append(("hub", hub.server, f"agent {hub.agent}; spaces push here" + (
            "" if quirq.installed() else f", but {quirq.HELPER} is not installed")))
    for name, where, what in rows:
        print(spec.clean(f"{name:<6} {where:<34} {what}"))
    return 0


def _ask(question: str) -> bool:
    """Yes only when someone at a terminal types y; without a terminal the answer is no."""
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        return False
    print(f"xo: {question} [y/N] ", end="", file=sys.stderr, flush=True)
    try:
        return sys.stdin.readline().strip().lower() in ("y", "yes")
    except (EOFError, KeyboardInterrupt):
        return False


def _typed(question: str) -> str | None:
    """What someone at a terminal types (--yes never answers it); without a terminal, None."""
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        return None
    print(f"xo: {question}: ", end="", file=sys.stderr, flush=True)
    try:
        return sys.stdin.readline().strip()
    except (EOFError, KeyboardInterrupt):
        return None


def _seconds(text: str) -> float:
    """A --timeout value: a finite number of seconds above zero."""
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid number of seconds: {text!r}") from None
    if not (math.isfinite(value) and value > 0):
        raise argparse.ArgumentTypeError(f"invalid number of seconds: {text!r}")
    return value


def _serve(args: argparse.Namespace) -> int:
    from xo import server  # imported only here: the CLI never loads server code

    return server.serve(args.host, args.port)


def _add_send(p: argparse.ArgumentParser) -> None:
    p.add_argument("--data", metavar="JSON|@FILE|-", help="the JSON body, inline, from a file, or stdin")
    p.add_argument("--field", action="append", metavar="KEY=VALUE",
                   help="set one top-level body field; VALUE is JSON when it parses. Repeat it")
    p.add_argument("--dry-run", action="store_true",
                   help="print the request and send nothing; the API key never shows, and the provider keys "
                        "and bot tokens the spec marks as secrets show as <hidden>")
    p.add_argument("--show-secrets", action="store_true",
                   help="with --dry-run, show those provider keys and bot tokens as given")


def _common(key: bool = True) -> argparse.ArgumentParser:
    """Options accepted before or after the command, so a misplaced --api-key is still parsed."""
    c = _Parser(add_help=False)
    if key:
        c.add_argument("--api-key", default=argparse.SUPPRESS, metavar="KEY|-",
                       help="the XO API key; - reads it from stdin (default $XO_API_KEY, then the key xo login "
                            "saved, both safer)")
    c.add_argument("--url", default=argparse.SUPPRESS,
                   help="the server XO API commands go to (default $XO_URL, then the one xo login saved, "
                        "then https://xo.quirq.dev)")
    c.add_argument("--spec", default=argparse.SUPPRESS, metavar="FILE",
                   help="an OpenAPI JSON file (default $XO_SPEC, then the one bundled with xo)")
    c.add_argument("--timeout", type=_seconds, default=argparse.SUPPRESS, help="seconds per request (default 30)")
    return c


def _redacted(text: str, argv: list[str], key: str | None = None, others: list[str] | None = None) -> str:
    """xo's own error text with every key it could hold replaced: the one in use, $XO_API_KEY, any
    --api-key value wherever the user typed it, and the body's provider keys and bot tokens."""
    for secret in (key, *_secrets(argv), *(s for s in others or [] if len(s) >= MIN_SECRET)):
        if secret and secret != "-":
            text = redact(text, secret)
    return text


def _command_word(argv: list[str]) -> str | None:
    """The first word that is not an option or a global option's value: the command."""
    skip = False
    for arg in argv:
        if skip:
            skip = False
        elif arg == "--":
            return None
        elif arg in _VALUED:
            skip = True
        elif not arg.startswith("-"):
            return arg
    return None


def _is_create(op: spec.Operation) -> bool:
    """One of XO's space creates, which `xo create space NAME KIND` runs instead of `xo KIND`."""
    return op.method == "POST" and not op.server and op.path.strip("/") in names.SPACE_KINDS


def _endpoints(sub: argparse._SubParsersAction, common: argparse.ArgumentParser, argv: list[str],
               space_kinds: argparse._SubParsersAction | None = None) -> None:
    """One command per endpoint, from a local spec (never the network, so --help stays offline).

    A spec that cannot be used leaves the built-in commands working; any other command stops with
    one line naming the spec and why.
    """
    pre = _Parser(add_help=False)
    pre.add_argument("--spec")
    known, _ = pre.parse_known_args(argv)
    where = known.spec or os.environ.get(spec.SPEC_ENV) or "bundled with xo"
    try:
        local = spec.load_local(known.spec)
        if local is not None:
            ops = spec.operations(local)
            creates = [op for op in ops if _is_create(op)]
            commands.register(sub, [op for op in ops if op not in creates], [common], _add_send, _endpoint)
            _spaces_help(sub, ops)
            for op in creates:  # `xo KIND` itself is gone: main() says what replaced it
                kind = op.path.strip("/")
                if space_kinds is not None:
                    p = space_kinds.add_parser(kind, parents=[common], help=commands._line(op),
                                               description=commands._about(op))
                    commands.add_operation(p, op, _add_send, _create_space, skip={"name"})
    except (XoError, ValueError, TypeError, RecursionError, argparse.ArgumentError) as e:
        command = _command_word(argv)
        if command in ("ops", "call", "api", "serve", "login", "logout", "status"):
            return  # they say for themselves when they need the spec
        reason = str(e) if isinstance(e, XoError) else f"cannot use spec {where}: {type(e).__name__}: {e}"
        print(f"xo: {spec.clean(_redacted(reason, argv))}", file=sys.stderr)
        if command is not None:
            sys.exit(1)


def _spaces_help(sub: argparse._SubParsersAction, ops: list) -> None:
    """`xo spaces --help` says what the command does with no --space-id too (see _lists_spaces)."""
    p = sub.choices.get("spaces")
    if p is None or not any(op.method == "GET" and op.path == "/spaces/{spaceId}" for op in ops):
        return
    p.description = ("With nothing after it: the spaces linked to your account, as xo list spaces shows them. "
                     "With --space-id ID: " + (p.description or ""))
    for action in p._actions:
        if action.option_strings == ["--space-id"] and action.help:
            action.help = action.help.replace(" (required)", " (leave it out to list your spaces)")
    for choice in sub._choices_actions:
        if choice.dest == "spaces":
            choice.help = "the spaces linked to your account; with --space-id ID, " + (choice.help or "")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if _command_word(argv) in names.SPACE_KINDS:  # nothing is parsed or sent, so no value is echoed
        print(f"xo: {_moved(_command_word(argv))}", file=sys.stderr)
        return 1
    if _command_word(argv) == "user-metadata":
        print("xo: xo user-metadata is gone; xo me shows your own profile and metadata", file=sys.stderr)
        return 1
    if _command_word(argv) in attach.TOOLS:  # xo gh / xo sh: the rest goes to that tool as it is
        word = _command_word(argv)
        if argv[0] != word:
            print(f"xo: put {word} first: xo {word} ARGS (xo's own options do not apply to it)", file=sys.stderr)
            return 2
        try:
            return attach.run(word, argv[1:])
        except XoError as e:
            print(f"xo: {spec.clean(str(e))}", file=sys.stderr)
            return 1
    _Parser.argv = argv
    _Parser.flags = set()
    common = _common()
    parser = _Parser(prog="xo", description=__doc__, parents=[common],
                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commit = selfupdate.installed_commit()
    parser.add_argument("--version", action="version",
                        version=f"xo {__version__}" + (f" ({commit[:7]})" if commit else ""))
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    o = sub.add_parser("ops", parents=[common], help="list the API's operations")
    o.add_argument("filter", nargs="?", help="keep operations whose id, path or tag contains this")
    o.add_argument("--json", action="store_true", help="print them as JSON, with their parameters")
    o.set_defaults(run=_ops)

    c = sub.add_parser("call", parents=[common], help="run one operation from the spec")
    c.add_argument("operation", help="its id, as `xo ops` prints it")
    c.add_argument("--param", action="append", metavar="NAME=VALUE",
                   help="a path, query or header parameter; repeat it")
    _add_send(c)
    c.add_argument("--yes", action="store_true", help="needed to send a DELETE")
    c.set_defaults(run=_call)

    a = sub.add_parser("api", parents=[common],
                       help="send any request (through the xo server, only the creates and GET /spaces/{id} "
                            "pass); non-GET changes things on XO, DELETE needs --yes")
    a.add_argument("method", type=str.upper, choices=[m.upper() for m in spec.METHODS])
    a.add_argument("path", help="starting with /, relative to the API base")
    a.add_argument("--query", action="append", metavar="NAME=VALUE", help="a query parameter; repeat it")
    _add_send(a)
    a.add_argument("--yes", action="store_true", help="needed to send a DELETE")
    a.set_defaults(run=_api)

    for word, tool in attach.TOOLS.items():  # listed for --help; main runs them before parsing
        sub.add_parser(word, help=tool.about, add_help=False)

    keyless = _common(key=False)
    li = sub.add_parser("login", parents=[keyless],
                        help="log in to every service the xo server lists (me and xo with your XO API key), "
                             "and to GitHub with gh's login, or to the one named")
    li.add_argument("service", nargs="?", choices=(*KEY_SERVICES, "github"),
                    help="only this one (xo and me both mean the XO API key; xo-server and xo-platform "
                         "are their old names)")
    li.add_argument("--key", action="store_true",
                    help="paste an XO API key instead of signing in in a browser (the only way when the xo "
                         "server has no browser login; a key piped in on stdin is always read)")
    li.set_defaults(run=_login)
    lo = sub.add_parser("logout", parents=[keyless],
                        help="delete the key and addresses xo login saved, and log gh out of github.com "
                             "(asked first)")
    lo.set_defaults(run=_logout)
    st = sub.add_parser("status", parents=[keyless],
                        help="each service, its address, and whether you are logged in (never a key)")
    st.set_defaults(run=_status)

    s = sub.add_parser("serve", help="run the xo server that holds the Clerk credentials (see docs/server.md)")
    s.add_argument("--host", default="127.0.0.1", help="address to listen on (default 127.0.0.1)")
    s.add_argument("--port", type=int, default=8787, help="port to listen on (default 8787)")
    s.set_defaults(run=_serve)

    pj = sub.add_parser("projects", parents=[common],
                        help="show the projects list in your private metadata, or add one (the xo server makes "
                             "the change and touches nothing else)")
    pjsub = pj.add_subparsers(dest="action", metavar="ACTION")
    pa = pjsub.add_parser("add", parents=[common], help="add NAME to your projects")
    pa.add_argument("name", metavar="NAME", help="1 to 64 letters, digits, spaces, _ . or -")
    pj.set_defaults(run=_projects, action=None)

    mk = sub.add_parser("create", parents=[common], help="create a project or a space and record it in your "
                                                         "private metadata (the xo server makes the change)")
    mksub = mk.add_subparsers(dest="what", required=True, metavar="WHAT")
    mp = mksub.add_parser("project", parents=[common],
                          help="add a project and make its folder here: a GitHub URL or OWNER/REPO is cloned into "
                               "./REPO and called REPO, any other name gets an empty git repository (add its repo "
                               "later with xo connect)")
    mp.add_argument("target", metavar="NAME|URL", help=names.PROJECT_RULE + ", or https://github.com/OWNER/REPO")
    mp.add_argument("repo", nargs="?", metavar="URL",
                    help="the project's https://github.com/OWNER/REPO, when NAME is also given (NAME must be REPO "
                         "or OWNER/REPO)")
    mp.set_defaults(run=_create_project)
    ms = mksub.add_parser("space", parents=[common], usage="xo create space [-h] [NAME] [--github] [--owner OWNER] [--yes] | NAME KIND [flags]",
                          help="create a space and record it in your spaces: on XO with xo create space NAME KIND, "
                               "or a folder, one branch per git repo in it on the quirq hub (on GitHub only with --github), "
                               "with xo create space [NAME]")
    ms.add_argument("space_name", metavar="NAME", nargs="?",
                    help=names.XO_NAME_RULE + "; with no KIND, " + names.SPACE_RULE + ", and the folder ./NAME is "
                         "the space (with no NAME, this folder is, named after itself)")
    ms.add_argument("--github", "--gh", action="store_true",
                    help="with no KIND: put the space on GitHub, not the quirq hub (under your gh login, or --owner)")
    ms.add_argument("--owner", help="with no KIND: put the space on GitHub, not the quirq hub, under this GitHub user or "
                                    "organization (implies --github)")
    ms.add_argument("--yes", action="store_true", help="with no KIND: make the space and push it (public) without "
                                                         "asking")
    ms.set_defaults(run=_create_space)
    space_kinds = ms.add_subparsers(dest="kind", required=False, metavar="KIND", action=_KindOrName,
                                    help="the kind of space XO makes; leave it out to make a folder the space, on "
                                         "the quirq hub (or GitHub)")
    cn = sub.add_parser("connect", parents=[common],
                        help="set a project's ref in one of your spaces, give a project its repo, or make a new "
                             "space entry")
    cn.add_argument("first", metavar="PROJECT|SPACE",
                    help="a project or space name; xo tells which from your projects (project:NAME or "
                         "space:NAME says it outright)")
    cn.add_argument("second", nargs="?", metavar="SPACE",
                    help="the other name: the space the project goes in, or the project when the first "
                         "name is the space; a project not in your projects yet is added first")
    cn.add_argument("--ref", help="a branch, tag or commit sha for the project (default main)")
    cn.add_argument("--id", help="with a space name alone, an XO space you already have (XO must confirm your key "
                                 "can read it)")
    cn.add_argument("--repo", metavar="URL", help="with a project name alone, the project's GitHub repo; the project "
                                                  "is recorded as OWNER/REPO, its folder becomes ./REPO")
    cn.set_defaults(run=_connect)
    for verb, about in (("install", "clone or fetch a project here, or each of a space's projects into ./SPACE at its "
                                    "ref"),
                        ("update", "push a project's branch, or record the refs checked out under ./SPACE in the "
                                   "space (refused if the space moved on: run xo sync)"),
                        ("sync", "pull --rebase and push a project, or merge a space's changes with yours and "
                                 "record the result")):
        w = sub.add_parser(verb, parents=[common], help=about)
        w.add_argument("target", metavar="project:NAME|space:NAME")
        w.set_defaults(run=_workspace)
    sh = sub.add_parser("share", parents=[common],
                        help="invite a user to a copy of one of your spaces or GitHub projects (it waits in "
                             "their shared list until they accept or reject it)")
    sh.add_argument("target", metavar="space:NAME|project:NAME")
    sh.add_argument("username", metavar="USERNAME", help="their XO username")
    sh.set_defaults(run=_share)
    for verb, about in (("accept", "add an invite from your shared list: a space as a space of your own, a "
                                   "project into one of your spaces (shows what it adds and asks first)"),
                        ("reject", "take an invite off your shared list (its sender can share it again)")):
        iv = sub.add_parser(verb, parents=[common], help=about)
        iv.add_argument("id", metavar="ID", help="the invite's id, as xo list shared shows it")
        if verb == "accept":
            iv.add_argument("--as", dest="as_name", metavar="NAME",
                            help="accept a space under another name (when you already have one called that)")
            iv.add_argument("--space", metavar="NAME", help="the space of yours a shared project goes in")
            iv.add_argument("--ref", metavar="REF", help="the shared project's branch, tag or sha (default main)")
            iv.add_argument("--yes", action="store_true", help="accept without asking")
        iv.set_defaults(run=_invite)
    ls = sub.add_parser("list", parents=[common], help="show your projects and spaces, or one of them, or the invites "
                                                       "shared with you")
    ls.add_argument("what", nargs="?", choices=("projects", "spaces", "shared"))
    ls.set_defaults(run=_list)

    _endpoints(sub, common, argv, space_kinds)

    args = parser.parse_args(argv)
    for name, default in GLOBAL_DEFAULTS.items():
        if not hasattr(args, name):
            setattr(args, name, default)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    if args.command != "serve":
        ran = selfupdate.before(argv)
        if ran is not None:
            return ran
    try:
        code = args.run(args)
        sys.stdout.flush()
        return code
    except BrokenPipeError:
        # `xo ops | head -1`: the reader left. Point stdout at devnull so the exit flush is quiet.
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError):
            pass
        return 0
    except XoError as e:
        text = _redacted(str(e), argv, getattr(args, "resolved_key", None), getattr(args, "secret_values", None))
        print(f"xo: {spec.clean(text)}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        client = getattr(args, "client", None)
        sent = client is not None and client.in_flight
        print("xo: interrupted" + (f"; {MAYBE_RECEIVED}" if sent else ""), file=sys.stderr)
        return 130
    except Exception as e:  # noqa: BLE001 - one line, never a traceback that could carry the key
        text = _redacted(str(e), argv, getattr(args, "resolved_key", None), getattr(args, "secret_values", None))
        print(f"xo: unexpected {type(e).__name__}: {spec.clean(text)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
