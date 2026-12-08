"""Backend texts: the constants structure, coded errors in the HTTP answer, and the checks that keep code, backend texts and frontend texts in step."""
import ast, json, re, subprocess
from pathlib import Path

import pytest

from backend.strings import T, TEXTS, Msg, leaves
from backend.util.errors import BadRequest, HttpError, NotFound

ROOT = Path(__file__).resolve().parents[2]            # app/


def test_msg_knows_its_key_and_fills_placeholders():
    assert isinstance(T.errors.auth.notLoggedIn, str) and T.errors.auth.notLoggedIn.key == "errors.auth.notLoggedIn" and T.errors.auth.notLoggedIn == "not logged in"
    assert T.errors.db.duplicate.fill(constraint="pairs_key") == "duplicate: pairs_key" and T.errors.db.duplicate.fill() == "duplicate: {constraint}"      # a missing value stays visible


def test_texts_are_read_only_and_a_typo_fails():
    with pytest.raises(AttributeError): T.errors.auth.notLoggedIn2
    with pytest.raises(AttributeError): T.errors.auth = None


def test_coded_errors_keep_their_builtin_type_and_carry_key_and_params():
    e = BadRequest(T.errors.db.duplicate, constraint="x")
    assert isinstance(e, ValueError) and str(e) == "duplicate: x" and e.key == "errors.db.duplicate" and e.params == {"constraint": "x"} and e.status == 400
    assert isinstance(NotFound(T.errors.db.reference), LookupError) and HttpError(429, T.errors.auth.throttled, headers={"Retry-After": "7"}).headers == {"Retry-After": "7"}
    assert BadRequest(T.errors.db.other, message=object()).body()["error"]["params"]["message"].startswith("<object")                                    # parameters are always JSON-safe


def test_http_answer_has_key_params_and_the_plain_detail(client, anon):
    s, b = anon.post("/api/auth/login", {"login": "nobody", "password": "wrong-password"})
    assert s == 401 and b == {"detail": "invalid credentials", "error": {"key": "errors.auth.invalidCredentials", "params": {}}}
    s, b = anon.get("/api/users"); assert s == 401 and b["error"]["key"] == "errors.auth.notLoggedIn"
    s, b = client.post("/api/exchanges", {"name": "x", "kind": "cex", "api_base": "ftp://x"}); assert s == 400 and b["error"]["key"] == "errors.validation.apiBase"


def _code_refs():
    refs = {}
    for f in (ROOT / "backend").rglob("*.py"):
        if f.name == "strings.py": continue
        for m in re.finditer(r"\bT\.([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)", f.read_text()):
            ref = m.group(1).removesuffix(".fill")                    # a text is used by its key; .fill() is the call on it
            refs.setdefault(ref, set()).add(str(f.relative_to(ROOT)))
    return refs


def test_every_text_referenced_in_code_exists_and_none_is_unused():
    keys = {k for k, _ in leaves(TEXTS)}; refs = _code_refs()
    missing = {r: fs for r, fs in refs.items() if r not in keys and not any(k.startswith(r + ".") for k in keys)}
    assert not missing, missing
    assert not [k for k in keys if k not in refs and not any(r == k or k.startswith(r + ".") for r in refs)], "unused texts"


def test_settings_texts_come_from_strings(client):
    s, rows = client.get("/api/settings")
    assert s == 200 and rows
    by = {r["key"]: r for r in rows}
    assert by["collector.enabled"]["label"] == T.settings.label.collector.enabled and by["collector.enabled"]["help"] == T.settings.help.collector.enabled
    assert by["feed.bybit.max_streams"]["group"] == T.settings.group.feed.fill(label="Bybit") and by["feed.bybit.max_streams"]["unit"] == T.settings.unit.none
    assert by["sched.jupiter.rps"]["unit"] == T.settings.unit.perSecond and by["dex.raydium.price_max_age_s"]["help"].endswith("older than this.")


def test_no_sentence_is_written_in_code():
    """No raise, log line or print carries its text: every one comes from strings.py (plan step 3)."""
    raises = {"BadRequest", "NotFound", "Forbidden", "Upstream", "HttpError", "Refused", "Unauthorized", "Throttled", "RuntimeError", "ValueError", "LookupError"}
    literal = lambda a: a and isinstance(a[0], ast.Constant) and isinstance(a[0].value, str)
    bad = []
    for f in (ROOT / "backend").rglob("*.py"):
        if f.name == "strings.py": continue
        for n in ast.walk(ast.parse(f.read_text())):
            if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call):
                fn = n.exc.func; name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
                if name in raises and literal(n.exc.args): bad.append(f"{f.name}:{n.lineno} raise {name}")
            if isinstance(n, ast.Call):
                fn = n.func
                if isinstance(fn, ast.Attribute) and fn.attr in {"info", "warning", "error", "debug", "exception"} and isinstance(fn.value, ast.Name) and fn.value.id == "log" and literal(n.args): bad.append(f"{f.name}:{n.lineno} log.{fn.attr}")
                if isinstance(fn, ast.Name) and fn.id == "print" and literal(n.args): bad.append(f"{f.name}:{n.lineno} print")
    assert not bad, bad


def test_every_error_key_has_a_frontend_text_with_the_same_placeholders():
    js = "import('./frontend/js/strings.js').then(m => console.log(JSON.stringify(m.S.errors)))"
    out = subprocess.run(["node", "--input-type=module", "-e", js.replace("./frontend", str(ROOT / "frontend"))], capture_output=True, text=True, check=True).stdout
    front = dict(leaves(json.loads(out)))
    back = {k.removeprefix("errors."): v for k, v in leaves(TEXTS) if k.startswith("errors.")}
    assert set(front) == set(back), (set(front) ^ set(back))
    ph = lambda s: sorted(re.findall(r"\{(\w+)\}", s))
    assert not [k for k in back if ph(back[k]) != ph(front[k])]
