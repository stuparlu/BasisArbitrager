"""Backend texts: the constants structure, coded errors in the HTTP answer, and the checks that keep code, backend texts and frontend texts in step.

Rule (his order of 9 Dec): every string of the backend lives in `backend/common/constants/BA<Type>Constants.py`; outside that folder the only
literal text allowed is a format spec inside an f-string (`f"{x:,.2f}"`), because Python allows no expression there.
"""
import ast, json, re, subprocess
from pathlib import Path

import pytest

from backend.common.constants.BAAccountCheckConstants import BAAccountCheckConstants
from backend.common.constants.BACommonConstants import BACommonConstants
from backend.common.constants.BAErrorsConstants import BAErrorsConstants
from backend.common.constants.BAFieldConstants import BAFieldConstants
from backend.common.constants.BALogConstants import BALogConstants
from backend.common.constants.BANotifyTextConstants import BANotifyTextConstants
from backend.common.constants.BASettingsTextConstants import BASettingsTextConstants
from backend.common.constants.BAWebSocketConstants import BAWebSocketConstants
from backend.common.dependencies.errors import BABadRequestError as BadRequest, BAHttpError as HttpError, BANotFoundError as NotFound
from backend.common.text import BATextMessage as Msg

ROOT = Path(__file__).resolve().parents[2]            # app/

# the text categories: (class, attribute) — every one is a Group of Msg leaves
CATEGORIES = [
    (BAErrorsConstants, "errors"), (BACommonConstants, "common"), (BASettingsTextConstants, "settings"),
    (BALogConstants, "log"), (BAWebSocketConstants, "ws"), (BAAccountCheckConstants, "accountCheck"), (BANotifyTextConstants, "notify"),
]


def _walk(group, out):
    for _, value in vars(group).items():
        if isinstance(value, Msg): out[value.key] = value
        else: _walk(value, out)
    return out


def texts():
    """Every backend text, keyed by its full key path (`errors.auth.notLoggedIn`)."""
    out = {}
    for cls, attr in CATEGORIES: _walk(getattr(cls, attr), out)
    return out


def test_msg_knows_its_key_and_fills_placeholders():
    text = BAErrorsConstants.errors.auth.notLoggedIn
    assert isinstance(text, Msg) and text.key == "errors.auth.notLoggedIn" and text == "not logged in"
    assert BAErrorsConstants.errors.db.duplicate.fill(constraint="pairs_key") == "duplicate: pairs_key" and BAErrorsConstants.errors.db.duplicate.fill() == "duplicate: {constraint}"      # a missing value stays visible


def test_texts_are_read_only_and_a_typo_fails():
    with pytest.raises(AttributeError): BAErrorsConstants.errors.auth.notLoggedIn2
    with pytest.raises(AttributeError): BAErrorsConstants.errors.auth = None


def test_every_category_is_a_constant_file_with_its_own_class():
    for cls, attr in CATEGORIES:
        assert Path(cls.__module__.replace(".", "/") + ".py").name == f"{cls.__name__}.py"
        assert isinstance(getattr(cls, attr), object) and vars(getattr(cls, attr))


def test_coded_errors_keep_their_builtin_type_and_carry_key_and_params():
    e = BadRequest(BAErrorsConstants.errors.db.duplicate, constraint="x")
    assert isinstance(e, ValueError) and str(e) == "duplicate: x" and e.key == "errors.db.duplicate" and e.params == {"constraint": "x"} and e.status == 400
    assert isinstance(NotFound(BAErrorsConstants.errors.db.reference), LookupError) and HttpError(429, BAErrorsConstants.errors.auth.throttled, headers={"Retry-After": "7"}).headers == {"Retry-After": "7"}
    assert BadRequest(BAErrorsConstants.errors.db.other, message=object()).body()["error"]["params"]["message"].startswith("<object")                                    # parameters are always JSON-safe


def test_http_answer_has_key_params_and_the_plain_detail(client, anon):
    s, b = anon.post("/api/auth/login", {"login": "nobody", "password": "wrong-password"})
    assert s == 401 and b == {"detail": "invalid credentials", "error": {"key": "errors.auth.invalidCredentials", "params": {}}}
    s, b = anon.get("/api/users"); assert s == 401 and b["error"]["key"] == "errors.auth.notLoggedIn"
    s, b = client.post("/api/exchanges", {"name": "x", "kind": "cex", "api_base": "ftp://x"}); assert s == 400 and b["error"]["key"] == "errors.validation.apiBase"


def _code_refs():
    """{key path: files} of every text a module reads (`BAErrorsConstants.errors.auth.notLoggedIn` -> errors.auth.notLoggedIn)."""
    refs = {}
    classes = {cls.__name__: attr for cls, attr in CATEGORIES}
    for f in (ROOT / "backend").rglob("*.py"):
        if "common/constants" in str(f): continue
        for m in re.finditer(r"\b(" + "|".join(classes) + r")\.(" + "|".join(classes.values()) + r")\.([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)", f.read_text()):
            ref = f"{m.group(2)}.{m.group(3)}".removesuffix(".fill")       # a text is used by its key; .fill() is the call on it
            refs.setdefault(ref, set()).add(str(f.relative_to(ROOT)))
    return refs


def test_every_text_referenced_in_code_exists_and_none_is_unused():
    keys = set(texts()); refs = _code_refs()
    missing = {r: fs for r, fs in refs.items() if r not in keys and not any(k.startswith(r + ".") for k in keys)}
    assert not missing, missing
    assert not [k for k in keys if k not in refs and not any(r == k or k.startswith(r + ".") for r in refs)], "unused texts"


def test_settings_texts_come_from_the_constants(client):
    s, rows = client.get("/api/settings")
    assert s == 200 and rows
    by = {r["key"]: r for r in rows}
    texts_ = BASettingsTextConstants.settings
    assert by["collector.enabled"]["label"] == texts_.label.collector.enabled and by["collector.enabled"]["help"] == texts_.help.collector.enabled
    assert by["sched.jupiter.rps"]["unit"] == texts_.unit.perSecond and by["dex.jupiter.max_quote_age_s"]["help"] == texts_.help.dex.max_quote_age_s.fill(label=BAFieldConstants.JUPITER)


def test_no_string_literal_lives_outside_the_constants():
    """His order of 9 Dec: every string is in backend/common/constants/BA<Type>Constants.py. The only exception Python forces is a format spec
    inside an f-string (`f"{x:,.2f}"`), where no expression may stand."""
    bad = []
    for f in (ROOT / "backend").rglob("*.py"):
        if "common/constants" in str(f): continue
        tree = ast.parse(f.read_text())
        docstrings, specs = set(), set()
        for n in ast.walk(tree):
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body \
               and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant) and isinstance(n.body[0].value.value, str):
                docstrings.add(id(n.body[0].value))
            if isinstance(n, ast.FormattedValue) and n.format_spec is not None:
                for x in ast.walk(n.format_spec):
                    if isinstance(x, ast.Constant): specs.add(id(x))
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings and id(n) not in specs:
                bad.append(f"{f.relative_to(ROOT)}:{n.lineno} {n.value[:40]!r}")
    assert not bad, bad


def test_logging_is_only_reached_through_the_logger():
    """His order: one class logs, and there is one output path. No module outside common/logger/ may import Python's `logging`
    (uvicorn's own records arrive through BALogHandler, which is inside that package)."""
    bad = []
    for f in (ROOT / "backend").rglob("*.py"):
        if "common/logger" in str(f) or "__pycache__" in str(f): continue
        for node in ast.walk(ast.parse(f.read_text())):
            if isinstance(node, ast.Import) and any(alias.name.split(".")[0] == "logging" for alias in node.names): bad.append(str(f.relative_to(ROOT)))
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "logging": bad.append(str(f.relative_to(ROOT)))
    assert not bad, bad


def test_every_error_key_has_a_frontend_text_with_the_same_placeholders():
    js = "import('./frontend/js/common/literals/index.js').then(m => console.log(JSON.stringify(m.S.errors)))"
    out = subprocess.run(["node", "--input-type=module", "-e", js.replace("./frontend", str(ROOT / "frontend"))], capture_output=True, text=True, check=True).stdout
    def flat(tree, path=""):
        for k, v in tree.items():
            p = f"{path}.{k}" if path else k
            if isinstance(v, dict): yield from flat(v, p)
            else: yield p, v
    front = dict(flat(json.loads(out)))
    back = {k.removeprefix("errors."): v for k, v in texts().items() if k.startswith("errors.")}
    assert set(front) == set(back), (set(front) ^ set(back))
    ph = lambda s: sorted(re.findall(r"\{(\w+)\}", s))
    assert not [k for k in back if ph(back[k]) != ph(front[k])]
