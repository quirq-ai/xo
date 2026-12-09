# xo user guide

`xo` is one command line for two XO services and GitHub. One `xo login` logs you in to all of them.

| Service | Address | What it does | You log in with |
|---|---|---|---|
| me | `https://xo.quirq.dev` | the xo server: answers `xo me`, holds the list of services, passes creates on to the platform | your XO API key (`ak_...`) |
| xo | `https://dev.xo.builders` | XO Cloud: creates spaces (Claude Code, Codex, OpenClaw, ...) | the same key, through me |
| github | `https://github.com` | your GitHub account, through the GitHub CLI (`gh`) | gh's own login, in your browser |

xo saves your keys only on your machine; the xo server stores none. Your XO key is still sent to
the xo server and the platform on every call, and a create copies it into the new space.

**Changed:** XO's platform was `https://app.xo.builders` before this version. Creates now go to
`https://dev.xo.builders`.

## Install

Follow the [quickstart](quickstart.md) step 1 (Python 3.11 or newer, one paste). For `github`,
also install the [GitHub CLI](https://cli.github.com) (`brew install gh` on a Mac).

### Auto-update

xo can keep itself up to date. It is off unless an `auto-update` file next to xo login's key
names the commit xo was installed at; [qq-setup](https://github.com/quirq-ai/setup) will write it
once its "keep qq and xo up to date" option ships (until then nothing turns it on). With that file:

- At most once a day xo starts a background check that reads setup's reviewed commits
  (`pins.json` on setup's `main`). Your command never waits for it, so xo works offline.
- When that check found a newer reviewed xo, the next command updates xo first (the same
  `pip install --force-reinstall --no-deps` setup runs) and then runs on the new xo. If the update
  fails, the command runs on the xo you have, and xo tries again an hour later.
  On Windows a running `xo.exe` cannot be replaced, so the command runs on the xo you have while
  a background helper waits for every xo to exit, then updates; the next xo uses it.
- "Newest" is whatever setup's `main` says, so if setup moves its pin back, xo follows it back.
- An xo installed another way (another commit by hand, or from a checkout) is never touched;
  setup's Update puts it back under auto-update. Nothing runs when `CI` is set. One update runs at
  a time: a command that finds another update running runs on the xo it has.
- What it did is in `auto-update.log` next to the key. `xo --version` names the installed commit.

## Log in

```sh
xo login          # all services
xo login xo       # only the XO key (me and xo)
xo login github   # only GitHub (gh auth login, unless gh is already connected)
xo status         # each service, its address, and whether you are logged in
xo logout         # deletes your XO key; logs gh out (asks first)
```

`xo login` prints the addresses first. Then:
- **me / xo:** if a key you saved before still works, it says "already logged in" and doesn't ask.
  Otherwise, when the xo server has browser login set up, xo prints a link and opens it: sign in
  to XO in your browser, and the browser comes back to xo on this machine (`127.0.0.1`). The xo
  server then sends xo your account's key: the one browser login made you before, or a new one
  that works for 90 days. Over SSH the browser cannot come back to the remote machine: connect
  with `ssh -L 8976:127.0.0.1:8976` (the port xo prints), or use `xo login --key`. Without browser
  login, with `xo login --key`, or with a key piped in, paste your XO API key at the prompt
  (nothing shows while you type).
- **github:** xo asks GitHub who gh is logged in as. If that works, it says "already connected".
  Otherwise it runs `gh auth login` for github.com, which opens your browser; then it checks again.
  xo never sees or saves the GitHub token: gh keeps it. If `GH_TOKEN` or `GITHUB_TOKEN` is set in
  your terminal, gh uses that instead, and xo says so.
  gh may then ask "Authenticate Git with your GitHub credentials?" (not when it already is git's
  login), and xo prints a line saying so first. Yes (gh's default) makes gh git's login for
  github.com, which changes `~/.gitconfig` or the github.com login your system keeps for git (the
  Keychain on a Mac). Answer `n` to leave git as it is.

The key and github each end with one line (`xo: me: ...`, `xo: github: ...`): logged in, already logged in, skipped (CLI not installed), or failed and why. One
failure does not stop the others.

## Create spaces (xo)

```sh
xo --help                                        # every command
xo create space --help                           # the kinds of space
xo create space NAME claude-code --help          # the flags of one kind

xo create space my-cc claude-code --volume-size 20 --providers-anthropic-api-key -
                                                 # my-cc on XO, recorded in your spaces as my-cc
xo create space my-codex codex --volume-size 20
xo create space my-ag antigravity --volume-size 20
xo create space                                  # no NAME, no KIND: this folder as a space on the quirq hub
                                                 # (xo login must have found one), nothing on XO
xo create space dev                              # no KIND: the folder ./dev as space dev, the same way
xo create space dev --github                     # on GitHub instead (--gh too), under your gh login
xo create space dev --owner me                   # on github.com/me/dev (implies --github)
xo create space NAME openclaw --help             # needs a provider key and a chat-channel token
xo create space NAME hermes --help
xo create space NAME xo-cowork --help
xo spaces --space-id THE_ID                      # a space you created, with its URLs
xo me                                            # your profile: name, image, email, public and private metadata
xo projects                                      # the projects list in your private metadata
xo projects add my-app                           # add one; the server writes only that list
xo create project https://github.com/juanfont/headscale
                                                 # called headscale, cloned into ./headscale; your
                                                 # projects list shows it with its owner beside it
xo create project headscale https://github.com/juanfont/headscale   # the same: a name and a URL must match
xo create project notes                          # a project with no GitHub remote: ./notes, git init
xo connect notes --repo https://github.com/OWNER/REPO
                                                 # give it its repo later: called REPO from then on;
                                                 # ./notes gets that origin if it has none and moves
                                                 # to ./REPO (not moved if its origin is another repo)
xo connect headscale my-cc --ref main            # put a project in a space, at a branch, tag or sha
xo connect https://github.com/OWNER/REPO my-cc   # not in your projects yet: xo adds it, then puts
                                                 # it in my-cc (xo install space:my-cc clones it)
xo connect dev                                   # a new space entry in your metadata, no XO space
xo connect old --id THE_ID                       # an entry for an XO space you already have, or
                                                 # the id for an entry made without one
xo spaces                                        # your spaces, with their projects and refs (also xo list spaces)
xo list                                          # your projects and your spaces together
xo install space:dev                             # ./dev/REPO for each project, at its ref
xo update space:dev                              # push each branch with new commits under ./dev (to the
                                                 # quirq hub once xo login found one), record the refs
xo sync space:dev                                # rebase and push each branch, merge the refs, record
xo share space:dev bob                           # invite bob to a copy of dev (its name and projects)
xo list shared                                   # the invites waiting on you, each with an id
xo accept 0123abcd0123abcd                       # a shared space: show it, ask, then add it as your own
xo accept 0123abcd0123abcd --as dev2             # the same, when you already have a space called dev
xo accept 4567cdef4567cdef --space dev           # a shared project: into your space dev, at main
xo reject 0123abcd0123abcd                       # take it off (its sender can share it again)
xo install project:headscale                     # clone it here, or fetch and fast-forward it
xo update project:headscale                      # git push its branch (never forced)
xo sync project:headscale                        # git pull --rebase, then push
```

- `xo connect` takes plain names and works out which is which from your projects: `xo connect
  headscale test2` puts the project headscale in the space test2 (`xo connect test2 headscale`
  too), and `xo connect dev` makes a space entry. When both names are your projects, the one that
  is also a space is the space (refused if both or neither are). For a space named like one of your
  projects, say `xo connect space:NAME`; `project:` and `space:` in front still work everywhere.
- A project you name in `xo connect PROJECT SPACE` that is not in your projects yet is added first,
  as `xo create project` does but without making its folder (`xo install` does that), then put in
  the space; xo says so on stderr. Give it as `OWNER/REPO` or a GitHub URL for a repo; a plain
  name becomes a project with no repo, which `xo connect NAME --repo URL` can give one later.
  When neither name is your project, the one that is your space is the space (refused if both
  are, and when the other name could be a space you do not have yet). Nothing is added when the
  space is missing. A plain name close to one of your projects' (a typo, most likely) is refused
  with the one it is close to: xo has no delete, so say `project:NAME` to add it anyway. If the
  space then refuses the project (it is full, say), the project stays in your projects.
- `xo install`, `update` and `sync` use your own git and its login, over https only and without
  submodules. A space's projects go in `./SPACE/REPO`; `./SPACE/.xo/state.json` remembers the
  space's rev and refs as installed. A project with no GitHub remote is left as it is.
  - A GitHub project is recorded as `OWNER/REPO` and called by its `REPO` in every command, in
    `./REPO`. When another of your projects (or of the space's) is called the same, say a fork and
    its upstream, or a plain project, call it by its `OWNER/REPO`; its folder is `./OWNER/REPO`,
    as before short names. A plain project keeps its own name. A repo called `.xo` always goes in
    `./OWNER/.xo`, since `.xo` holds a space's own state.
  - xo looks for a checkout in `./REPO` and `./OWNER/REPO` (where an older xo put it) and uses it
    only when its origin, every fetch and push URL, is that repository in an https, `git@` or
    `ssh://` form. A folder whose origin is another repository, or carries a login
    (`https://USER@github.com/...`), is refused: move it, or point its origin at the repository.
  - `xo install`, `update` and `sync project:P` look P up in your projects first, so they need the
    xo server.
  - `xo create space` with no NAME and no KIND makes the folder you run it in the space, named
    after that folder (or the name its space already has); `xo create space NAME` makes the folder
    `./NAME` the space, making the folder when it is not there (an empty space until you put git
    repositories in it and run it again there; if it stops at the GitHub step, run it again there
    to push it). Either way it publishes
    it: the repository is public (or the quirq hub's, which anyone can read, once xo login found a
    hub: see The quirq hub below), anyone can read it, and what is pushed stays public (xo deletes
    nothing). Each git repository under that folder becomes a branch named by its path (`api`, or
    `work/api` for one inside a plain folder `work`), holding its files as they are now, not its
    history. Folders that are not git repositories and hold none, files outside the repositories,
    hidden folders, `node_modules`, `venv` and repositories more than 6 folders down are not
    included, and a repository in a folder called `main` or `xo-space` is refused. It lists each repository with its size
    and asks first (`--yes` skips the question, and then pushes without asking when the
    repository is already there); say no and run it inside the folder that holds the
    repositories you mean. When the folder has no `.git`, it makes one (bare, so nothing here is
    checked out or changed; git run inside a folder here that is not its own repository now finds
    this `.git` and says it needs a work tree), and `main` is the index. When the folder is already
    a git repository, xo attaches to it: it adds one branch per repository and keeps the index on a
    branch `xo-space`, and never changes your branches, checkout, staged changes or
    `.git/info/exclude`. A branch stays xo's only while it is where xo last left it and is not
    checked out in any worktree: commit on one, or check it out, and xo never moves or deletes it again (a
    repository whose branch it was is then refused, and one that is gone leaves it as it is). A repository whose branch would clash with one of yours (here or on
    GitHub, in any case, or a branch inside its name) is refused, and so is a folder that is a
    worktree or submodule of another repository. It follows each repository's `.gitignore`, that folder's own `.gitignore`
    and a repository's `.git/info/exclude`, and always
    leaves out `.env` files (any case, `.env.*`, `.env-*`, `*.env`, `.envrc`), keys, credential
    stores (`.aws`, `.ssh`, `.gnupg`, `.kube`, `.docker`, `.npmrc`, `.netrc`, `.git-credentials`
    and more), `.github/workflows` and repositories inside a repository. It stops before anything is
    pushed on a file that holds or is named like a key, token or password, a file over 100 MB, a
    Git LFS pointer, a file git-crypt keeps encrypted, or a bare repository. xo cannot find every
    secret (one in an archive, say), so look through the repositories first. `main` holds a README
    listing the branches, `xo-space.json` with one hash of every branch's files (sha256 over each
    branch's git tree id), and an `update` script. With `--github` (or `--gh`, or `--owner`),
    the repository is `github.com/OWNER/NAME`, OWNER your gh login or `--owner`, or, in a folder
    that was already a git repository, the GitHub repository its origin is (an origin elsewhere, or with a login in it, is refused; one is added
    when there is none); when it is not there (or is private: xo checks with no login at
    all), xo prints a link to make it, empty, and waits for Enter, then pushes with your own git;
    one GitHub redirects (renamed or moved) is refused. The space goes in your spaces once it is
    pushed. Run it again to commit what changed, on top of what GitHub has now (a commit made
    here but never pushed is replaced, so a file you left out before the first push is not in the
    history, and a repository you delete and make again starts with none of the old history; a
    private one cannot be updated); a branch whose folder is gone stays as GitHub has it, and one
    never pushed is dropped. Only the index and the branches it lists are pushed. A clone's own
    exclude is followed also where its `.git` is a file (a worktree or submodule), and a key or
    token in UTF-16 text stops it too. It refuses your home folder, `/`, folders holding `.ssh`,
    `.aws` or `.gnupg`, any hidden folder of your home (`~/.config`, `~/.aws`) and `~/Library`, a
    folder inside another git repository (the folder may be one itself), and a repository's own
    `.git` folder.
  - `update` first pushes each checkout's branch that has commits its upstream lacks (refused if
    the remote is ahead: run `xo sync`); a branch with nothing new is not pushed, so a repo you
    cannot push to is no problem until you commit to it. Then it sends the branch (or, when detached, the commit) each checkout is on,
    and is refused when the space changed since: run `xo sync`. A ref its remote does not have is
    refused too, so nobody else's install breaks. With nothing changed it records nothing.
  - `sync` first rebases each checkout's branch on its upstream and pushes it when it has new
    commits, then takes the
    space's changes and keeps yours; if both changed the same project (or the space dropped one you
    changed) it stops and changes nothing. If git cannot rebase a branch cleanly, xo undoes the
    rebase and says so.
  - A checkout with uncommitted changes is never touched, and a folder that is not a checkout of
    its own is refused. Pushes are never forced, go to the branch's upstream remote (not a
    `pushRemote`), and need a branch (not a detached HEAD). Tags and commits are left where they
    are.
- **The quirq hub.** When the xo server keeps a quirq hub, `xo login` asks it for your hub agent
  (the builder of the GitHub account connected to your XO account, named after its login, with
  your username as its display name; with none connected, the hub step says where to connect
  one) and hands the agent's token to the hub's own client (`spacehub`,
  from quirq-ai/space-hub, which brings `git-remote-quirq`; it needs Node 22), which keeps it; xo
  saves only the hub's address and the agent's name, and `xo status` shows them. Without the
  client, `xo login` says how to install it: a space's projects then push to GitHub as before,
  and `xo create space` stops until it is installed (or put that space on GitHub with `--github`).
  With it, a space's
  GitHub projects work through the hub, a relay for you and your agents while the work is under
  way; GitHub stays where the work ends up:
  - each checkout gets a second remote, always called `quirq` and always a quirq URL,
    `quirq://hub.quirq.dev/AGENT/OWNER--REPO`. `origin`, the upstreams and everything GitHub
    sees stay as they are, so `git push` and pull requests work as before. A `quirq` remote that
    points anywhere else is refused, never changed.
  - `install` fetches the hub too and takes a branch from there when the hub has it (the space's
    latest work); a new local branch still tracks GitHub's when GitHub has it.
  - `update` pushes each branch with commits the hub lacks to the hub, never to GitHub (a branch
    GitHub already has and the hub does not is not copied); `sync` rebases on the hub's branch
    first. The ref recorded may be a branch only the hub has. Push to GitHub yourself (`git push`
    in that folder, a pull request) when the work is done.
  - Anyone can read the hub in this version: what `update` and `sync` push there, commits not on
    GitHub yet included, can be read by anyone. So a project GitHub does not show to everyone (xo
    checks with no login at all) is refused before anything is sent.
  - `sync` never rewrites a commit GitHub already has (it fetches origin first to know): when your
    branch and the hub's have both moved on and yours holds commits on GitHub, it stops and asks you
    to merge the hub's in by hand.
  - `xo create space` puts a folder space on the hub too, as your agent's space NAME
    (`quirq://hub.quirq.dev/AGENT/NAME`), made there when it is missing, with no GitHub repository
    and no link to follow: the `.git` xo makes gets a `quirq` remote (when the folder was a git
    repository already, xo pushes by URL and leaves its remotes alone). Anyone can read what is
    pushed there, so before anything is made xo refuses a folder, or a git repository in it, whose
    `origin` is not a GitHub repository anyone can read (asked with no login, from the URL as
    written). A branch holds a repository's files as they are now, so after xo builds the branches
    (in `./.git` only), a repository with no `origin`, or whose branch holds any file that is not in
    its HEAD commit, or whose HEAD is in none of the branches GitHub has now (asked with no login,
    not your `origin/*` refs), goes there only when you type the space's name at the terminal;
    `--yes` does not answer that, so without a terminal nothing is pushed (and a `./.git` that run
    made is removed). The files xo built are compared, not `git status`, so no index flag or config
    hides one.
    The hub is the only place it goes unless you say GitHub: `--github` (or `--gh`) puts it on
    GitHub instead, under your gh login or `--owner OWNER` (which implies `--github`). With no hub
    found by `xo login`, or for a space already on GitHub, `xo create space` without `--github`
    stops before anything is made and says so. A name with `--` in it is refused on the hub, which keeps those for the
    projects' copies (`OWNER--REPO`).
  - Without the hub's client, `xo login` deletes what xo saved about the hub (if anything) and
    says "skipped"; a space's projects then push to GitHub as before, and `xo create space` stops
    (unless you give `--github`), until you install it and log in again.
  - `project:P` commands stay on GitHub. `xo logout` deletes what xo saved
    about the hub; the hub's client keeps its own login (`spacehub auth logout`).
- `xo share` puts an invite in the other user's `shared` list; nothing else of theirs is changed
  or shown to you. A space's local projects are left out of it.
  - Accepting a space copies its name and projects into your own metadata as a new space at rev 1.
    Accepting a project puts it in the space of yours you name with `--space`, at `--ref` (default
    `main`). Either way the projects are added to your projects too, which xo needs to install and
    update them. Later changes on either side do not reach the other.
  - Invites count toward your 6KB, but all of them together take at most 1.5KB; accepting or
    rejecting one gives its room back.
  - A share to a username that does not exist, or to someone whose list is full, gets the same
    "could not share" answer. After a reject the sender can share again. A share that works
    does tell you the username exists.
  - Only GitHub projects can be shared, since nobody else could install a local one.
  - After a share works, xo prints (on stderr, so the JSON on stdout is unchanged) a short message
    to send the other person: the line that installs xo, a link to the quickstart, and the
    `xo login`, `xo list shared`, `xo accept ID` and `xo install` commands that take the invite.
    xo sends it nowhere itself.
  - `xo list shared` shows each sender's username now. An invite sent again gets a new id, so
    `xo accept` never takes something other than what you saw.
- `xo claude-code`, `xo codex` and the other old create commands are gone; each says to use
  `xo create space NAME KIND`.
- A project is named after its repo. `xo connect P --repo URL` is refused while P is in a
  space, since the space would still name it P. It gives `./P` that origin only when it has none,
  and leaves the folder where it is unless every fetch and push URL of its origin is that
  repository, so `xo update` never pushes to the wrong place.
- XO keeps space names in lowercase, so `xo create space MyDev codex` creates and records `mydev`,
  and says so.
- Add `--dry-run` to `xo create space` to see the request without sending it.
  `xo create project` and `xo connect` have no `--dry-run`.
- `-` makes xo ask for a key or token without showing it. Only one `-` works per command; put any
  other secret in a JSON file and pass it with `--data @FILE`. The file holds part of the request
  body, and the flags you give are added to it. For example, `body.json` holding
  `{"providers": {"anthropic": {"enabled": true, "apiKey": "sk-ant-..."}}}` with
  `xo create space my-cc claude-code --volume-size 20 --data @body.json` (leave `name` out of the
  file: NAME sets it). Make the file readable only by
  you (`chmod 600 body.json`) and delete it afterwards.
- Every create except `nebius-openclaw` copies your XO key into the new space, and xo says so as it
  sends.
- XO has no delete or list: `xo list spaces` shows the spaces xo recorded, with their XO ids.

## Other addresses

| To change | Flag | Variable |
|---|---|---|
| the xo server (and so the list) | `--url URL` | `XO_URL` |
| the XO key for one command | `--api-key -` (the same hidden prompt) | |

A saved key is only ever sent to the address it was saved with: for a one-off `--url`, give the key
with `--api-key -`.

## How to test it

Each step says what you should see. Nothing here creates anything until step 5.

1. `xo --version` prints `xo 0.1.0`, and, once you run an xo with auto-update, the commit it was installed from, such as `(abc1234)`.
2. `xo login` prints the three addresses, then `xo: me: logged in as ...` and
   `xo: github: connected to github.com as ...` (or `skipped` without gh).
3. `xo status` shows three lines: me `key saved by xo login`, xo, and github `logged in as ...`.
4. `xo spaces --space-id 00000000-0000-0000-0000-000000000000` ends with `HTTP 404: Space not found`:
   your key reaches the platform at dev.xo.builders, and its `/api/core/v1` is there (step 2 checks
   the same way). A 401 means the platform does not know the key. `HTTP 404: XO answered 404 without
   a JSON object` means the platform has no core API at that address; then `xo login` in step 2 fails the same way and saves nothing.
5. `xo create space test-1 codex --volume-size 20 --dry-run`, then without `--dry-run` to really
   create; `xo list spaces` then shows test-1.
6. `xo logout`, then `xo status`: `not logged in` for me, and for github if you answered yes to
   logging gh out. Answer N and it stays logged in.

If a step fails, the line starting `xo:` says why.

## Reference

Every command and what it sends, the services, server mode, how commands are named, the lower-level
commands and the safety rules. (This was the README's second half.)

### Every command

```sh
xo login                        # every service the xo server lists: your XO API key (from the
                                # XO team) for me and xo, and gh's own login for GitHub
                                # (or: export XO_API_KEY=ak_..., which wins over the saved key)
xo status                       # each service, its address, and whether you are logged in

xo --help                       # every command
xo create space --help          # the kinds of space
xo create space NAME openclaw --help   # the flags one kind takes

xo create space my-codex codex --volume-size 20
xo create space my-cc claude-code --volume-size 20 --providers-anthropic-api-key ""
xo create space my-claw openclaw --volume-size 20 \
  --providers-anthropic-api-key "$ANTHROPIC_API_KEY" \
  --notification-channels-telegram-bot-token "$TELEGRAM_BOT_TOKEN"
xo create space                                  # this folder, named after itself: one branch per git repo in it, on the quirq hub
xo create space dev --github                     # the folder ./dev, on GitHub instead (--gh too; --owner YOU picks the owner)
xo create project notes                          # an empty repository at ./notes
xo create project https://github.com/juanfont/headscale  # called headscale, cloned into ./headscale
xo spaces --space-id 6f1c2c1e-...   # connection URLs for a space you own

xo gh pr list                    # GitHub's gh, with these arguments
xo sh project list               # the quirq hub's client spacehub (sh for short), on the hub xo login found
```

| Command | Request | Body |
|---|---|---|
| `xo create space NAME KIND` | `POST /me/spaces` on your xo server: it creates the space through XO (`POST /KIND`) with NAME as its name there, then records it in your `spaces` as NAME | the flags of KIND, below |
| `xo create space [NAME]` | no KIND: after you say yes, the folder (this one, named after itself, or `./NAME`, made if it is not there) gets one branch per git repository under it (its files, not its history) and an index branch that lists them: a new bare `.git` with `main` as the index, or, when the folder is already a git repository, that one, with the index on `xo-space` and your own branches untouched. Pushed to the hub project AGENT/NAME (in the agent's own space) on the quirq hub `xo login` found (made there with `spacehub project create` if missing; with no hub it stops and says so), or, only with `--github`/`--gh` (or `--owner`), to `github.com/OWNER/NAME`, or the GitHub repository the folder's origin is (a link to make it if it is missing); then `POST /me/spaces/connect`, nothing on XO | none |
| &nbsp;&nbsp;KIND `claude-code` | `POST /claude-code` | volume size; Anthropic provider |
| &nbsp;&nbsp;KIND `codex` | `POST /codex` | volume size |
| &nbsp;&nbsp;KIND `antigravity` | `POST /antigravity` | volume size |
| &nbsp;&nbsp;KIND `hermes` | `POST /hermes` | volume size; providers; Telegram or Slack |
| &nbsp;&nbsp;KIND `openclaw` | `POST /openclaw` | volume size; at least one provider and one channel |
| &nbsp;&nbsp;KIND `xo-cowork` | `POST /xo-cowork` | volume size; providers; channels |
| &nbsp;&nbsp;KIND `nebius-openclaw` | `POST /nebius-openclaw` | Token Factory key, Telegram token (feature flagged) |
| `xo spaces --space-id ID` | `GET /spaces/{spaceId}` | none |
| `xo login [xo\|github] [--key]` / `logout` | every listed service (or the one named): gets the XO key by browser sign-in when the server offers it (else, or with `--key`, asks for it), checks it with XO (a space that doesn't exist) and saves it with the address, and logs gh in to github.com / deletes the key and asks before logging gh out | none |
| `xo status` | each service's address and whether you are logged in; never a key | none |
| `xo me` | `GET /me` on your xo server; prints `{"xo": {username, imageUrl, ..., "public_data": {...}, "private_data": {...}}}` | none |
| `xo projects` / `xo projects add NAME` | `GET` / `POST /me/projects` on your xo server: the `projects` list in your own private metadata; the server makes the change and writes only that list | the name only |
| `xo create project NAME [URL]` | `GET` and `POST /me/projects`, then clones `https://github.com/OWNER/REPO` into `./REPO` (`./OWNER/REPO` when another of your projects is called `REPO`), or `git init ./NAME` for a plain name, with your own git. A project with a repo is recorded as `OWNER/REPO` and called `REPO`, so give a URL alone, or a NAME that is its `REPO` or `OWNER/REPO` | the name only |
| `xo connect P S` / `xo connect S` | `POST /me/spaces/S/projects` / `POST /me/spaces/connect`: a project's ref in a space, or a new space entry in your metadata | `--ref` (default main) / `--id` for an XO space you already have |
| `xo connect P --repo URL` | `POST /me/projects/connect`: a project made with a name only gets its repo and is recorded as `OWNER/REPO`; `./P` gets that origin if it has none and moves to `./REPO` (left in place unless its origin, fetch and push, is that repository) | the name and `OWNER/REPO` |
| `xo list projects\|spaces\|shared` | `GET /me/projects` / `GET /me/spaces` / `GET /me/shared`; projects show as `{"name": "headscale", "owner": "juanfont"}`; `xo list` alone shows `{"projects": [...], "spaces": [...]}` | none |
| `xo spaces` | `GET /me/spaces`: the spaces linked to your account, as `xo list spaces` shows them (with `--space-id ID` it is XO's `GET /spaces/{spaceId}`) | none |
| `xo share space:S\|project:O/R USERNAME` | `POST /me/share`: an invite in that user's `shared` list, holding the space's name and projects (never its id) | none |
| `xo accept ID` / `xo reject ID` | `GET /me/shared` and a y/N, then `POST /me/shared/accept`: in one write, a shared space into your spaces or a shared project into the space you name, its projects into your projects, the invite off / `POST /me/shared/reject`: the invite off (the sender can share again) | `--as NAME` (accept a space under another name), `--space NAME` and `--ref REF` (where a shared project goes), `--yes` |
| `xo install space:S` / `project:P` | `GET /me/spaces`, then your own git: each project cloned or fetched into `./S/REPO` at its ref / P cloned, or fetched and fast-forwarded | none |
| `xo update space:S` / `project:P` | `git push` of each branch under `./S`, then `PUT /me/spaces/S` with the refs checked out (refused if the space changed) / `git push` of P's branch | none |
| `xo sync space:S` / `project:P` | `git pull --rebase` and push of each branch, then merges the space's changes with yours and `PUT`s them / `git pull --rebase` and push | none |
| `xo gh ARGS` / `xo sh ARGS` | none from xo: runs `gh ARGS`, or `spacehub ARGS` with `SPACEHUB_SERVER` set to the hub `xo login` found (no hub: it says to run `xo login`), in this terminal, and exits with its code. Neither gets `XO_API_KEY` or other services' tokens; gh never gets `GH_HOST`. `sh` is a word inside xo only: the hub's client is installed as `spacehub`, never as `sh` (the system shell). Put it first: `xo gh ...`, not `xo --json gh ...`. Another CLI is one entry in `src/xo/attach.py` | none |

A GitHub project is called by its repo's name in every command (`project:headscale`); when another
of your projects has that name, call it by its `OWNER/REPO` (its folder is then `./OWNER/REPO`). A
repo named like such an `OWNER` folder goes in `./OWNER/REPO` too (`suraj/suraj` beside `suraj/react`),
so no project's folder is ever inside another's. A checkout an older xo put in `./OWNER/REPO` is still
used there.

`xo projects`, `xo list projects`, `xo create project` and `xo connect P --repo` print your
projects as `[{"name": "headscale", "owner": "juanfont"}, {"name": "notes"}]`; a plain project has
no owner. Your metadata still records a GitHub project as `juanfont/headscale`, so nothing stored
changes.

Every space on XO is created with `xo create space NAME KIND`; the old `xo claude-code`, `xo codex`, ...
commands are gone and say so. It prints the recorded space and XO's answer, `id` included, and
`xo spaces` (or `xo list spaces`) shows it again later. The API has no list, delete, start or stop
endpoint, so `xo spaces --space-id ID` is the only way to XO's own view of a space.

The API is XO's platform, `https://dev.xo.builders/api/core/v1` (the `xo` service); xo
reaches it through the xo server (see Server mode and Services). Its spec is bundled with xo as
`src/xo/openapi.json`, written from the xo-swarm source (`app/api/[[...slugs]]/route.ts` and
`types/*-schema.ts` at 6dddd07aa) because the interactive docs sit behind a browser sign-in. To use
another spec, pass `--spec FILE` or set `XO_SPEC=FILE`.

Things to know:
- A new space's NAME is 1 to 32 letters, digits or hyphens, starting with a letter or digit, and
  not `new` or `create`. It is the space's name on XO and in your `spaces`, in lowercase as XO keeps it (xo says so when it
  changes it).
  A name you already use fails.
- `--volume-size` is in GB, 20 to 100.
- A provider or channel flag sends that object with `"enabled": true`, so
  `--providers-openai-api-key K` sends `{"openai": {"enabled": true, "apiKey": "K"}}`.
- The API checks the body before the key, so a bad body answers 422 with every problem listed,
  even with no key.
- Every create except `nebius-openclaw` stores the XO API key you call with inside the new space,
  as its `xo_api_key`. That key can create spaces and read the connection URLs, session tokens
  included, of every space you own, so anything that can read the new space's environment (an
  agent steered by a message, say) can act as you. xo prints a line saying so before each such
  create, and cannot turn it off. If XO will issue you a second key, use that one for creates.
- `xo spaces --space-id ID` prints `spaceApiUrl` and `openClawRestartUrl`, which carry a session token that
  expires within the hour. Treat them as secrets.
- Provider keys and bot tokens given as flags land in your shell history, and even from a variable
  (`"$ANTHROPIC_API_KEY"`) they show in the process list for as long as the request runs. Give the
  body with `--data @body.json` instead, or one key or token as `-` to type it (or pipe one line).
- A body field the command does not know is refused, since the server would drop it and create
  the space without that setting; `xo api` sends any body as given.
- If a create times out or is interrupted, the server may still have made the space: check before
  you retry.

### Services

One `xo login` covers two services, plus GitHub through the GitHub CLI (`gh`). The xo server lists the two at `/config` (no key needed); xo
ships the same list (`src/xo/services.json`) and uses its own copy when the server cannot give a
good one. The names follow the commands: `xo` for the creates, and `me` for the xo server that
answers `xo me`:

```json
{
  "schema": "xo-services/2",
  "xo": { "url": "https://dev.xo.builders", "about": "..." },
  "me": { "url": "https://xo.quirq.dev", "about": "..." }
}
```

| Service | Address | How you log in | Commands |
|---|---|---|---|
| `me` | the xo server: `--url`, `XO_URL`, the one `xo login` saved, else `https://xo.quirq.dev` (the `me` address in xo's own list) | your XO API key | `xo me` |
| `xo` | `https://dev.xo.builders`, reached through the xo server | the same XO API key | `xo create space NAME KIND` and `xo spaces --space-id ID` |
| `github` | `https://github.com` (not in the list; always github.com) | the GitHub CLI's own login (`gh auth login`), in your browser | `gh`, and git over https if you let gh set it up |

Every XO API command, creates included, goes to the xo server you logged in to: xo sends your key
to that one address, and the server passes it on to the `xo` address with each create. xo does not
use a served list's `me` address; the key's address is always `--url`, `XO_URL`, the one `xo login`
saved, else `https://xo.quirq.dev`.

**Changed: XO's platform is now `https://dev.xo.builders`, not `https://app.xo.builders`.** Every
create carries your XO API key, and it now goes to dev.xo.builders. The xo server takes the new
address on its next deploy unless `XO_CORE_API_URL` is set in its environment (in Vercel), which
overrides it; set `XO_CORE_API_URL=https://app.xo.builders/api/core/v1` to keep the old one.

The list holds addresses only, never keys. Keys stay on your machine: the XO key in
`~/.config/xo/credentials`, gh's token wherever gh keeps it. xo checks a served list: no key is
sent for it, no redirect is followed, every address must be plain https, and unknown services are
skipped with a line. `xo login xo` (or `me`) or `xo login github` does one service; `xo-server` and
`xo-platform`, the names before `xo-services/2`, still work. `xo logout` deletes the key and asks
before logging gh out of github.com.

### Server mode

XO API commands go to one address, the xo server (`https://xo.quirq.dev`, or `XO_URL`, or the one
`xo login --url` saved). `xo me` reads your Clerk account, which needs Clerk's
Secret Key. That key never goes on a user's machine: the same package runs as a server, `xo serve`,
on one deployment that holds it. The server passes every other command (the creates and
`xo spaces --space-id ID`) on to XO's core API under its `/api/core/v1`, with your key, as sent. XO's
platform checks keys with the same Clerk instance as that deployment, so a key from another
instance gets 401 from both. See
[server.md](server.md) and, to deploy it, [deploy-vercel.md](deploy-vercel.md).

### How commands are named

The command is the path without a leading `/api` or `/vN` and without its `{placeholders}`, joined
with dashes. When several methods share a path, each is an action: `list` and `get` (GET on the
collection or one item), `create` (POST), `update` (PATCH), `replace` (PUT), `delete` (DELETE).
Path, query and header parameters and the fields of a JSON body are the flags; a field nested in an
object is named by its path (`providers.anthropic.apiKey` is `--providers-anthropic-api-key`). A
body field the spec types as a string keeps the text you type; other values are JSON when they
parse. Required ones are checked before anything is sent. A spec that cannot be read leaves `ops`,
`call` and `api` working and makes generated endpoint commands stop with one line saying why.
The built-in `login`, `logout` and `serve` commands also work independently of the spec.

### Lower level

```sh
xo ops                          # every operation: id, method, path, summary
xo ops openclaw                 # only those whose id, path or tag mentions "openclaw"
xo ops spaces --json            # the same with their parameters

xo call create_codex --data '{"name": "my-codex", "volumeSize": 20}'
xo call create_codex --field name=my-codex --field volumeSize=20   # the body field by field
xo call create_openclaw --data @body.json                           # or from a file, or - for stdin
xo call get_space --param spaceId=ID
xo call create_codex --field name=x --field volumeSize=20 --dry-run # print the request, send nothing

xo api GET /spaces/ID                                               # any request, spec or not
```

Through the xo server only the creates and `GET /spaces/{spaceId}` pass; any other `xo api`
request, or an extra operation from your own `--spec`, gets the server's `HTTP 404: Not found`. To
send one straight to XO, add `--url https://dev.xo.builders` and give the key with `XO_API_KEY` or
`--api-key -` (the key `xo login` saved is only sent to the address it was saved with, so a one-run
`--url` always needs one of those).

`--param` fills path, query and header parameters, never `Authorization`, `Host`, `Cookie`,
`Proxy-*` or the other headers xo and HTTP own.
`--field` values are JSON when they parse (`false`, `5`, `["a"]`) and plain strings otherwise.
A request that is not a GET changes things on XO, so it prints one line on stderr before it goes.
`--dry-run` needs no key and sends nothing. It prints the request with the provider keys and bot
tokens the spec marks as secrets shown as `<hidden>`; add `--show-secrets` to see them. Those keys
and tokens are redacted from responses and errors too, like the API key.
Responses print as JSON on stdout. Any problem exits 1 with one line on stderr.

| Setting | Variable | Flag | Default |
|---|---|---|---|
| API key | `XO_API_KEY` | `--api-key -` (asks without echo on a terminal, else reads one line from stdin) | the key `xo login` saved in `$XDG_CONFIG_HOME/xo/credentials` (`~/.config/xo/credentials`); required for XO API calls except a dry run |
| Address | `XO_URL` | `--url` | the one `xo login` saved, then `https://xo.quirq.dev`; the core API is under its `/api/core/v1`. The flag wins over the variable. `XO_BASE_URL` and `XO_SERVER_URL` are no longer read: xo stops with a line saying so while either is set, unless `--url` or `XO_URL` is given |
| Spec | `XO_SPEC` | `--spec` | the copy bundled with xo |

`--api-key KEY` also works, but the key then lands in your shell history and in the process list
other users of the machine can read. Prefer `xo login`, the variable, or `--api-key -`. The flag wins
over the variable, and the variable over the saved key. The saved key is only sent to the address
it was saved with. xo refuses a saved key file that other users could read, or that is a symlink. The options go before or after the command.

### Safety

- The key goes only in the `Authorization: Bearer` header. xo reads the spec only from a file
  (the bundled one, `--spec` or `XO_SPEC`); it never fetches one from the API with your key. It is redacted from any response or
  error that echoes it, and tests check it never reaches stdout or stderr, including on argument
  errors and unexpected failures. An argument error never repeats a value you typed, so a
  mistyped key flag (`--api_key KEY`, `--token=KEY`, `--api-keyKEY`) stays off the screen. A key
  with anything but letters, digits and `_ . - + / =` is refused without being shown, and the key
  is also redacted where escaping changes any of its characters, in any mix: URL escaping (`%2F`,
  in either case, or double-encoded as `%252F`, and `+` read as a space), JSON (`\/`, `\u002f`)
  and HTML (`&#x2F;`, `&#47;`, zero-padded or not, and `&sol;`).
- xo never follows a redirect, so a redirect cannot carry the key to another host. A redirect to
  XO's sign-in page is reported as "this route does not accept an API key".
- Plain `http://` is refused except to this machine.
