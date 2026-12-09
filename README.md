# xo

`xo` turns a folder of git repositories into a space you can share. Log in once, make a space from
the folder you are in, and invite someone to a copy of it. It also creates agent spaces on
[XO Cloud](https://dev.xo.builders) (Claude Code, Codex, OpenClaw, ...) and wraps `gh`.

![Example terminal: xo login, xo create space dev, xo connect, xo share space:dev bob (output shortened)](https://raw.githubusercontent.com/quirq-ai/xo/main/docs/demo.svg)

## Start

You need Python 3.11 or newer, git, and an XO API key (from the XO team, for now). A space on the
quirq hub also needs the hub's client `spacehub` (Node 22); `xo login` says how to get it.

```sh
pipx install git+https://github.com/quirq-ai/xo  # installs the command xo (or use the quickstart)

xo login                                  # once: your XO key, the quirq hub, and GitHub through gh
xo create space dev                       # the folder ./dev becomes your space dev, on the quirq hub
xo connect https://github.com/OWNER/REPO dev   # put a GitHub project in it
xo share space:dev bob                    # invite the XO user bob to a copy of dev
```

bob sees the invite with `xo list shared`, takes it with `xo accept ID`, and `xo install space:dev`
clones its GitHub projects into `./dev`. An invite carries the space's name and its GitHub
projects; a project with no GitHub repository stays yours.

- [Quickstart](https://github.com/quirq-ai/xo/blob/main/docs/quickstart.md): install with a pinned commit, log in, check it works.
- [User guide](https://github.com/quirq-ai/xo/blob/main/docs/guide.md): every command, and the [reference](https://github.com/quirq-ai/xo/blob/main/docs/guide.md#reference) (what each
  command sends, services, safety).
- [Server](https://github.com/quirq-ai/xo/blob/main/docs/server.md): `xo serve`, the xo server at xo.quirq.dev.

The package is `quirq-xo`, not `xo`: PyPI's `xo` is an unrelated game, and `pip install -U xo`
would replace this tool with it. The command it installs is `xo`.

## Develop

```sh
python -m pip install -e ".[test]"
python -m pytest -q
```

Tests run against a fake API on 127.0.0.1 (`tests/conftest.py`) and a synthetic spec
(`tests/fixtures/openapi.json`); they never reach XO.

## License

Apache-2.0.
