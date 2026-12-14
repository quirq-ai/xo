"""The page `xo serve` answers at `/inference`: sign in with xo and make, list or revoke keys for an
inference API (an OpenAI-style gateway that accepts this Clerk instance's keys with the `inference`
scope).

Like the status page, one self-contained HTML page whose style and script are pinned by hash in its
Content-Security-Policy, so it can load nothing else and talk only to its own server. Every value is
rendered with textContent, never as HTML. Sign-in is Clerk's OAuth code flow with PKCE: the page keeps
the verifier in sessionStorage, Clerk sends the browser back here with a code, and the page hands
code and verifier to POST /inference/keys, which works once. A new key's secret is shown once and
kept nowhere: not in storage, not in the address bar.
"""

from __future__ import annotations

from xo.status_page import STYLE as _BASE, _hash

STYLE = _BASE + """
h2{font-size:16px;font-weight:600;margin:24px 0 8px}p{margin:8px 0}
button{font:inherit;border:1px solid var(--border);background:var(--fg);color:var(--bg);border-radius:8px;
padding:6px 14px;cursor:pointer}button.ghost{background:transparent;color:var(--fg)}button:disabled{opacity:.5;cursor:default}
input{font:inherit;border:1px solid var(--border);background:var(--bg);color:var(--fg);border-radius:8px;padding:6px 10px;
min-width:0;flex:1}
.row{display:flex;gap:8px;align-items:center;margin-top:12px;flex-wrap:wrap}
.msg{border:1px solid var(--border);border-radius:12px;padding:10px 14px}.msg.bad{color:var(--bad);background:var(--bad-bg)}
.fresh{border-color:var(--warn)}
code,pre{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:13px}
code.key{word-break:break-all;flex:1;background:var(--muted);border-radius:8px;padding:8px 10px}
pre{background:var(--muted);border:1px solid var(--border);border-radius:12px;padding:12px;overflow-x:auto;margin:8px 0}
td button{padding:2px 10px;font-size:13px}
"""

SCRIPT = """
"use strict";
const $ = (id) => document.getElementById(id);
const KEPT = "xo-inference-sign-in";
let cfg = null;
function b64url(bytes) {
  let s = ""; bytes.forEach((b) => { s += String.fromCharCode(b); });
  return btoa(s).replace(/\\+/g, "-").replace(/\\//g, "_").replace(/=+$/, "");
}
function random(n) { const a = new Uint8Array(n); crypto.getRandomValues(a); return b64url(a); }
async function challenge(verifier) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
  return b64url(new Uint8Array(d));
}
function say(text, bad) { const m = $("msg"); m.textContent = text; m.className = bad ? "msg bad" : "msg"; m.hidden = !text; }
function show(id, on) { $(id).hidden = !on; }
async function signIn(intent) {
  const verifier = random(48), state = random(24);
  sessionStorage.setItem(KEPT, JSON.stringify({ verifier, state, intent }));
  const q = new URLSearchParams({ response_type: "code", client_id: cfg.clientId, redirect_uri: cfg.redirect,
    scope: cfg.scope, state, code_challenge: await challenge(verifier), code_challenge_method: "S256" });
  location.assign(cfg.authorize + "?" + q.toString());
}
function examples() {
  const api = cfg.api, model = cfg.model || "MODEL_NAME";
  const chat = JSON.stringify({ model, messages: [{ role: "user", content: "Say hello in one sentence." }] });
  const stream = JSON.stringify({ model, stream: true, messages: [{ role: "user", content: "Count to five." }] });
  $("ex-env").textContent = "export INFERENCE_API_KEY=ak_...   # the key you made above";
  $("ex-models").textContent = "curl -s " + api + "/v1/models \\\\\\n  -H \\"Authorization: Bearer $INFERENCE_API_KEY\\"";
  $("ex-chat").textContent = "curl -s " + api + "/v1/chat/completions \\\\\\n  -H \\"Authorization: Bearer $INFERENCE_API_KEY\\" \\\\\\n" +
    "  -H \\"Content-Type: application/json\\" \\\\\\n  -d '" + chat + "'";
  $("ex-stream").textContent = "curl -sN " + api + "/v1/chat/completions \\\\\\n  -H \\"Authorization: Bearer $INFERENCE_API_KEY\\" \\\\\\n" +
    "  -H \\"Content-Type: application/json\\" \\\\\\n  -d '" + stream + "'";
  $("ex-usage").textContent = "curl -s " + api + "/v1/usage \\\\\\n  -H \\"Authorization: Bearer $INFERENCE_API_KEY\\"";
  $("ex-py").textContent = "# pip install openai\\nimport os\\nfrom openai import OpenAI\\n\\nclient = OpenAI(base_url=\\"" + api +
    "/v1\\", api_key=os.environ[\\"INFERENCE_API_KEY\\"])\\nanswer = client.chat.completions.create(\\n    model=\\"" + model +
    "\\",\\n    messages=[{\\"role\\": \\"user\\", \\"content\\": \\"Say hello in one sentence.\\"}],\\n)\\nprint(answer.choices[0].message.content)";
  show("use", true);
}
function cell(text) { const td = document.createElement("td"); td.textContent = text; return td; }
function render(data) {
  show("start", false); show("keys", true);
  $("plan").textContent = "Plan: " + data.plan + ". At most " + cfg.maxKeys + " keys at once.";
  if (data.key) { $("newkey").textContent = data.key; show("new", true); } else { show("new", false); }
  const rows = $("rows"); rows.replaceChildren();
  if (!data.keys.length) {
    const td = cell("No keys yet."); td.colSpan = 3; td.className = "empty";
    const tr = document.createElement("tr"); tr.append(td); rows.append(tr);
  }
  data.keys.forEach((k) => {
    const tr = document.createElement("tr");
    tr.append(cell(k.name), cell(k.createdAt ? new Date(k.createdAt).toLocaleString() : "-"));
    const td = document.createElement("td"); const b = document.createElement("button");
    b.className = "ghost"; b.textContent = "Revoke";
    b.addEventListener("click", () => {
      if (confirm("Revoke " + k.name + "? Anything using it stops working within a minute.")) signIn({ revoke: k.id });
    });
    td.append(b); tr.append(td); rows.append(tr);
  });
  $("make").disabled = data.keys.length >= cfg.maxKeys;
}
async function finish(params) {
  let kept = null;
  try { kept = JSON.parse(sessionStorage.getItem(KEPT) || "null"); } catch (e) { kept = null; }
  sessionStorage.removeItem(KEPT);
  history.replaceState(null, "", location.pathname);  // the code leaves the address bar at once
  if (params.get("error")) { say("Sign-in did not finish (" + params.get("error") + "). Try again.", true); show("start", true); return; }
  if (!kept || kept.state !== params.get("state")) { say("This sign-in was not started on this page. Try again.", true); show("start", true); return; }
  say("Working...");
  let out;
  try {
    const res = await fetch("/inference/keys", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.assign({ code: params.get("code"), verifier: kept.verifier }, kept.intent || {})) });
    out = await res.json();
  } catch (e) { say("The server did not answer. Try again.", true); show("start", true); return; }
  if (!out || !out.success) {
    say((out && out.error) || "Something went wrong.", true);
    if (out && out.data) render(out.data); else show("start", true);
    return;
  }
  say(out.data.revoked ? "Revoked." : "");
  render(out.data);
}
async function main() {
  let out = null;
  try { out = await (await fetch("/inference/config")).json(); } catch (e) { out = null; }
  if (!out || !out.success) { show("off", true); return; }
  cfg = out.data;
  examples();
  $("signin").addEventListener("click", () => signIn({}));
  $("refresh").addEventListener("click", () => signIn({}));
  $("make").addEventListener("click", () => {
    const name = $("name").value.trim();
    if (!/^[A-Za-z0-9][A-Za-z0-9 ._-]{1,38}[A-Za-z0-9._-]$/.test(name)) {
      say("Name the key: 3 to 40 letters, digits, spaces and . _ -", true); return;
    }
    signIn({ name });
  });
  $("name").addEventListener("keydown", (e) => { if (e.key === "Enter") $("make").click(); });
  $("copy").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText($("newkey").textContent); $("copy").textContent = "Copied"; }
    catch (e) { $("copy").textContent = "Select and copy it"; }
  });
  const params = new URLSearchParams(location.search);
  if (params.has("code") || params.has("error")) await finish(params); else show("start", true);
}
main();
"""

BODY = """<main>
<header><h1>Inference API keys</h1></header>
<p class="sub">Sign in with your xo account to make a key for the inference API, an OpenAI-compatible endpoint.</p>
<p id="msg" class="msg" hidden></p>
<div id="off" class="card" hidden>Inference keys are not set up on this server.</div>
<div id="start" class="card" hidden><p>Your keys are tied to your xo account. Sign in to see them or make one.</p>
<div class="row"><button id="signin">Sign in with xo</button></div></div>
<div id="new" class="card fresh" hidden><div class="label">Your new key. It is shown only this once.</div>
<div class="row"><code id="newkey" class="key"></code><button id="copy" class="ghost">Copy</button></div>
<p class="note">Keep it somewhere safe, such as a secret manager or an environment variable. It is not saved on this page.
If you lose it, revoke it and make another.</p></div>
<section id="keys" hidden><h2>Your keys</h2><p class="sub" id="plan"></p>
<div class="table"><table><thead><tr><th>Name</th><th>Made</th><th></th></tr></thead><tbody id="rows"></tbody></table></div>
<div class="row"><input id="name" maxlength="40" placeholder="Key name, such as my-app" aria-label="Key name">
<button id="make">Make a key</button><button id="refresh" class="ghost">Refresh</button></div>
<p class="note">Each change signs you in again with xo; if you are already signed in, that takes a moment.</p></section>
<section id="use" hidden><h2>Using your key</h2>
<pre id="ex-env"></pre>
<p>List the models:</p><pre id="ex-models"></pre>
<p>Ask a model:</p><pre id="ex-chat"></pre>
<p>Stream the answer:</p><pre id="ex-stream"></pre>
<p>See your usage:</p><pre id="ex-usage"></pre>
<p>From Python, with the OpenAI SDK:</p><pre id="ex-py"></pre></section>
</main>"""

PAGE = ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<meta name=\"robots\" content=\"noindex\"><title>Inference API keys</title>"
        f"<style>{STYLE}</style></head><body>{BODY}<script>{SCRIPT}</script></body></html>").encode()

CSP = (f"default-src 'none'; script-src {_hash(SCRIPT)}; style-src {_hash(STYLE)}; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
