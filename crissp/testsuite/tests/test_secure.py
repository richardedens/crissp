"""crissp secure (E12-F2-07, D-10): the page that registers the project's passkey, through its routes (lib/secure.py,
served by lib/serve.py) with the stand-in authenticator (tests/authenticator.py), and the owners it writes into
approvers.json (lib/owners.py). The first owner is registered at the page and approved as a gate at a terminal;
every later one needs an owner's touch, checked against approvers.json as committed. Never a real device."""

import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import owners
import passkey
import secure
import serve
from authenticator import HONEST, UP, Authenticator, Bend, other

ORIGIN = "http://localhost:8766"
APPROVERS = "crissp/testsuite/approvers.json"
PLATFORM = {"via": "devos", "key": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="}


class Clock:
    def __init__(self) -> None:
        self.at = 1000.0

    def __call__(self) -> float:
        return self.at


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def root(tmp_path):
    """A project whose approvers.json trusts a platform, as committed."""
    (tmp_path / "crissp" / "testsuite").mkdir(parents=True)
    (tmp_path / APPROVERS).write_text(json.dumps({"approvers": [PLATFORM]}))
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "start", "--allow-empty")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "approvers")
    return tmp_path


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def page(root, clock):
    return secure.Secure(root, secure.Sources(now=clock, person=lambda _: "Pat Owner <pat@example.org>"))


def _approvers(root: Path) -> dict:
    return json.loads((root / APPROVERS).read_text())


def _commit(root: Path) -> None:
    _git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "owners")


def _register(page, device: Authenticator, *, owner: Authenticator | None = None, bend: Bend = HONEST) -> tuple:
    code, begun = page.answer("/secure/begin", {}, ORIGIN)
    assert code == 200
    body = {
        "challenge": begun["challenge"],
        "credential": device.create(_raw(begun["challenge"]), ORIGIN, "localhost", bend),
    }
    if owner is not None:
        challenge = begun["owner"]["challenge"]
        body["owner"] = {"challenge": challenge, "assertion": owner.get(_raw(challenge), ORIGIN, "localhost")}
    return page.answer("/secure/register", body, ORIGIN)


def _raw(text: str) -> bytes:
    return passkey.unb64url(text)


def test_begin_asks_for_a_passkey_with_user_verification_on_localhost(page):
    code, begun = page.answer("/secure/begin", {}, ORIGIN)
    assert code == 200
    assert begun["rp"] == {"id": "localhost", "name": "crissp"}
    assert begun["person"] == "Pat Owner <pat@example.org>" and begun["user"]["name"] == begun["person"]
    assert len(_raw(begun["challenge"])) == 32 and len(_raw(begun["user"]["id"])) == 16
    assert begun["owner"] is None  # no owner yet: the first registration is approved at a terminal
    assert page.answer("/secure/begin", {}, ORIGIN)[1]["challenge"] != begun["challenge"]


@pytest.mark.parametrize("alg", ["ES256", "EdDSA"])
def test_the_first_registration_writes_the_owner_into_approvers_json(page, root, alg):
    device = Authenticator(alg=alg)
    code, done = _register(page, device)
    assert code == 200
    written = _approvers(root)
    assert written["approvers"] == [PLATFORM]  # the platforms it trusted stay
    [entry] = written["owners"]
    assert entry["person"] == "Pat Owner <pat@example.org>" and entry["alg"] == alg
    assert passkey.unb64url(entry["credential"]) == device.credential
    assert owners.read((root / APPROVERS).read_bytes())[0].credential.key == device.public()
    assert done["credential"] == entry["credential"] and done["file"] == APPROVERS
    assert f"crissp approve {APPROVERS}" in done["next"]  # a gate: approved at a terminal before it holds


def test_an_owner_only_in_the_working_tree_is_trusted_by_nobody(page, root):
    assert _register(page, Authenticator())[0] == 200
    assert page.answer("/secure/begin", {}, ORIGIN)[1]["owner"] is None  # not committed: no owner to ask


def test_a_second_registration_needs_an_owners_touch(page, root):
    first = Authenticator()
    _register(page, first)
    _commit(root)
    begun = page.answer("/secure/begin", {}, ORIGIN)[1]
    assert begun["owner"]["credentials"] == [passkey.b64url(first.credential)]
    second = other(first, 0xBEEF, b"the second passkey")
    code, refused = _register(page, second)
    assert code == 400 and "owner's touch" in refused["error"]
    assert len(_approvers(root)["owners"]) == 1
    code, _ = _register(page, second, owner=first)
    assert code == 200
    assert [passkey.unb64url(o["credential"]) for o in _approvers(root)["owners"]] == [
        first.credential,
        second.credential,
    ]


def test_a_touch_by_a_passkey_that_is_no_owner_is_refused(page, root):
    first = Authenticator()
    _register(page, first)
    _commit(root)
    stranger = other(first, 0xC0FFEE, b"a stranger")
    code, refused = _register(page, other(first, 0xBEEF, b"the second"), owner=stranger)
    assert code == 400 and "unknown" in refused["error"]


def test_an_owners_touch_without_user_verification_is_refused(page, root):
    first = Authenticator()
    _register(page, first)
    _commit(root)
    begun = page.answer("/secure/begin", {}, ORIGIN)[1]
    owner = {"challenge": begun["owner"]["challenge"]}
    owner["assertion"] = first.get(_raw(owner["challenge"]), ORIGIN, "localhost", Bend(flags=UP))
    second = other(first, 0xBEEF, b"the second")
    body = {"challenge": begun["challenge"], "credential": second.create(_raw(begun["challenge"]), ORIGIN, "localhost")}
    code, refused = page.answer("/secure/register", body | {"owner": owner}, ORIGIN)
    assert code == 400 and "user verification" in refused["error"]


def test_an_owners_touch_over_another_challenge_is_refused(page, root):
    first = Authenticator()
    _register(page, first)
    _commit(root)
    begun = page.answer("/secure/begin", {}, ORIGIN)[1]
    second = other(first, 0xBEEF, b"the second")
    body = {"challenge": begun["challenge"], "credential": second.create(_raw(begun["challenge"]), ORIGIN, "localhost")}
    body["owner"] = {
        "challenge": begun["challenge"],
        "assertion": first.get(_raw(begun["owner"]["challenge"]), ORIGIN, "localhost"),
    }
    code, refused = page.answer("/secure/register", body, ORIGIN)
    assert code == 400 and "challenge" in refused["error"]


def test_a_challenge_holds_once(page):
    device = Authenticator()
    begun = page.answer("/secure/begin", {}, ORIGIN)[1]
    body = {"challenge": begun["challenge"], "credential": device.create(_raw(begun["challenge"]), ORIGIN, "localhost")}
    assert page.answer("/secure/register", body, ORIGIN)[0] == 200
    code, refused = page.answer("/secure/register", body, ORIGIN)
    assert code == 400 and "challenge" in refused["error"]


def test_a_challenge_expires_after_five_minutes(page, clock):
    device = Authenticator()
    begun = page.answer("/secure/begin", {}, ORIGIN)[1]
    clock.at += secure.TTL + 1
    body = {"challenge": begun["challenge"], "credential": device.create(_raw(begun["challenge"]), ORIGIN, "localhost")}
    code, refused = page.answer("/secure/register", body, ORIGIN)
    assert code == 400 and "challenge" in refused["error"]


@pytest.mark.parametrize("challenge", ["bm90IGdpdmVu", 7, None])
def test_a_challenge_crissp_never_gave_is_refused(page, challenge):
    credential = Authenticator().create(b"x", ORIGIN, "localhost")
    code, refused = page.answer("/secure/register", {"challenge": challenge, "credential": credential}, ORIGIN)
    assert code == 400 and "challenge" in refused["error"]


def test_a_registration_without_user_verification_writes_nothing(page, root):
    before = (root / APPROVERS).read_bytes()
    code, refused = _register(page, Authenticator(), bend=Bend(flags=UP))
    assert code == 400 and "user verification" in refused["error"]
    assert (root / APPROVERS).read_bytes() == before


def test_a_registration_from_another_origin_is_refused(page):
    device = Authenticator()
    begun = page.answer("/secure/begin", {}, ORIGIN)[1]
    body = {"challenge": begun["challenge"], "credential": device.create(_raw(begun["challenge"]), ORIGIN, "localhost")}
    code, refused = page.answer("/secure/register", body, "http://localhost:9999")
    assert code == 400 and "origin" in refused["error"]


def test_the_same_passkey_twice_is_refused(page, root):
    device = Authenticator()
    _register(page, device)
    code, refused = _register(page, device)
    assert code == 400 and "already" in refused["error"]
    assert len(_approvers(root)["owners"]) == 1


@pytest.mark.parametrize("text", ["not json", "[1]"])
def test_an_approvers_json_that_is_no_object_is_left_alone(page, root, text):
    (root / APPROVERS).write_text(text)
    code, refused = _register(page, Authenticator())
    assert code == 400 and "approvers.json" in refused["error"]
    assert (root / APPROVERS).read_text() == text


def test_a_project_without_approvers_json_gets_one(page, root):
    (root / APPROVERS).unlink()
    _commit(root)
    assert _register(page, Authenticator())[0] == 200
    assert list(_approvers(root)) == ["owners"]


@pytest.mark.parametrize(
    ("path", "body", "code"),
    [
        ("/secure/register", [], 400),
        ("/secure/register", {"challenge": "x", "credential": {}}, 400),
        ("/secure/nothing", {}, 404),
    ],
)
def test_what_is_no_registration_is_refused(page, path, body, code):
    assert page.answer(path, body, ORIGIN)[0] == code


def test_a_credential_that_is_no_answer_is_refused(page):
    begun = page.answer("/secure/begin", {}, ORIGIN)[1]
    code, refused = page.answer("/secure/register", {"challenge": begun["challenge"], "credential": "no"}, ORIGIN)
    assert code == 400 and "navigator.credentials.create" in refused["error"]


def test_owners_reads_only_entries_it_can_check():
    good = {"person": "P", "credential": "aWQ", "alg": "ES256", "key": "BA==", "counter": 3, "at": "t"}
    data = {
        "owners": [
            good,
            good | {"alg": "RS256"},
            good | {"credential": "not+url"},
            good | {"key": "not base64!"},
            good | {"counter": "3"},
            "no entry",
        ]
    }
    [found] = owners.read(json.dumps(data).encode())
    assert found == owners.Owner(
        person="P", credential=passkey.Credential(id=b"id", alg="ES256", key=b"\x04", counter=3), at="t"
    )
    for nothing in (None, b"not json", b"[]", b'{"owners": {}}'):
        assert owners.read(nothing) == []


def _serve(root):
    httpd = serve.server(0, root, rebuild=lambda: None, ux=False)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def _post(port: int, path: str, data: bytes, origin: str | None) -> tuple[int, dict]:
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method="POST")
    if origin:
        request.add_header("Origin", origin)
    try:
        with urllib.request.urlopen(request) as answer:
            return answer.status, json.loads(answer.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_the_server_answers_the_page_from_its_own_origin_only(root):
    httpd, port = _serve(root)
    origin = f"http://localhost:{port}"
    try:
        code, begun = _post(port, "/secure/begin", b"{}", origin)
        assert code == 200 and begun["rp"]["id"] == "localhost"
        device = Authenticator()
        body = {
            "challenge": begun["challenge"],
            "credential": device.create(_raw(begun["challenge"]), origin, "localhost"),
        }
        assert _post(port, "/secure/register", json.dumps(body).encode(), origin)[0] == 200
        assert _post(port, "/secure/begin", b"{}", "https://evil.example")[0] == 403
        assert _post(port, "/secure/begin", b"{}", None)[0] == 403
        assert _post(port, "/secure/register", b"not json", origin) == (400, {"error": "The request is no JSON."})
        assert _post(port, "/secure/register", b"x" * (secure.MAX_BODY + 1), origin)[0] == 413
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert len(_approvers(root)["owners"]) == 1


def test_the_page_is_served_on_its_short_path(root):
    httpd, port = _serve(root)

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    try:
        with pytest.raises(urllib.error.HTTPError) as found:
            urllib.request.build_opener(Stay).open(f"http://127.0.0.1:{port}/secure")
        assert found.value.code == 302 and found.value.headers["Location"] == "/dashboard/secure.html"
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/dashboard/secure.html") as page:
            html = page.read().decode()
        assert "secure.js" in html and "://" not in html  # nothing from elsewhere: no CDN
    finally:
        httpd.shutdown()
        httpd.server_close()
