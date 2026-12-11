"""F-203: the product owner's yes, given on a platform the project trusts (lib/approvers.py): the platform (here
DevOS) asks crissp's question in its own app, where the agent's container has no session log and no terminal, and
signs the answer.
crissp approve records it only when the signature is a trusted key's (approvers.json as committed and approved, the
same file and token as a signed baseline: lib/signed.py), and the answer is exactly crissp's question now. Every way it
can be off refuses, with one sentence, and records nothing."""

import base64
import datetime
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import approvals_file
import approvers
import gatekeep
import signed

DEVOS = bytes(range(32))  # the platform's throwaway signing seed
AGENT = bytes(range(1, 33))  # a key an agent made for itself
NOW = datetime.datetime(2026, 12, 6, 10, 0, tzinfo=datetime.UTC)
BY = "Pat Owner <pat@example.org>"
WHY = "ruff 0.17 needs the new rule name"
GATE = b'[tool.ruff.lint]\nselect = ["S", "E"]\n'


@pytest.fixture(autouse=True)
def no_session_logs(monkeypatch):
    monkeypatch.setattr(gatekeep.asked, "answered", lambda *a, **k: None)


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


def key(seed: bytes) -> str:
    return base64.b64encode(signed.public_key(seed)).decode()


def answer_of(seed: bytes, payload: dict | bytes) -> str:
    """A signed answer as DevOS makes it (governance/approvals.py): the same token as a signed baseline."""
    if isinstance(payload, dict):
        return signed.make(payload, seed)
    return f"{signed._b64url(payload)}.{signed._b64url(signed.sign(seed, payload))}"


def trust_file(*seeds: bytes, via: str = "DevOS") -> str:
    return json.dumps({"approvers": [{"via": via, "key": key(s)} for s in seeds]}, indent=1) + "\n"


def project(tmp_path: Path, trust: str | None = None, approve_trust: bool = True) -> Path:
    """A project that trusts DevOS's key (committed, approved by the owner at their terminal), and a gate change."""
    root = tmp_path
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q")
    git(root, "config", "user.name", "Owner")
    git(root, "config", "user.email", "owner@example.org")
    (root / "pyproject.toml").write_text('[tool.ruff.lint]\nselect = ["S"]\n')
    if trust is not None:
        (root / approvers.APPROVERS).parent.mkdir(parents=True)
        (root / approvers.APPROVERS).write_text(trust)
        if approve_trust:
            gatekeep.approve(
                root, [approvers.APPROVERS], "trust DevOS", yes=gatekeep.Yes(ask=lambda q: True), out=io.StringIO()
            )
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "start")
    (root / "pyproject.toml").write_bytes(GATE)
    return root


def payload(**changes) -> dict:
    files = [("pyproject.toml", GATE)]
    return {
        "approval": gatekeep.asked.code(files, WHY),
        "at": "2026-12-06T09:55:00+00:00",
        "by": BY,
        "files": {"pyproject.toml": gatekeep.sha(GATE)},
        "via": "DevOS",
        "why": WHY,
    } | changes


def run(root: Path, answer: str, files=("pyproject.toml",), why=WHY, by=BY, via="DevOS") -> tuple[int, str]:
    out = io.StringIO()
    code = gatekeep.approve(
        root,
        list(files),
        why,
        gatekeep.Yes(now=lambda: NOW, platform={"by": by, "via": via, "answer": answer}),
        out=out,
    )
    return code, out.getvalue()


def approvals_of(root: Path, rel: str = "pyproject.toml") -> list[dict]:
    return [a for a in approvals_file.approvals(root) if a["file"] == rel]


def test_a_signed_answer_from_a_trusted_platform_approves_like_the_owners_own_yes(tmp_path):
    root = project(tmp_path, trust_file(DEVOS))
    code, said = run(root, answer_of(DEVOS, payload()))
    assert code == 0, said
    assert f"approved pyproject.toml ({gatekeep.sha(GATE)[:12]}) by {BY} (DevOS): {WHY}" in said
    assert approvals_of(root) == [
        {
            "file": "pyproject.toml",
            "sha256": gatekeep.sha(GATE),
            "why": WHY,
            "by": BY,
            "at": "2026-12-06T09:55:00+00:00",
            "via": "DevOS",
        }
    ]
    git(root, "add", "-A")
    assert gatekeep.check(root, gatekeep.staged(root)) == []  # the hook lets the commit through


def test_a_removal_and_a_non_ascii_reason_are_signed_the_same_way(tmp_path):
    root = project(tmp_path, trust_file(DEVOS))
    (root / "pyproject.toml").unlink()
    why = "één regel minder – ruff"
    files = [("pyproject.toml", None)]
    answer = answer_of(DEVOS, payload(files={"pyproject.toml": ""}, why=why, approval=gatekeep.asked.code(files, why)))
    assert "één".encode() in base64.urlsafe_b64decode(answer.split(".")[0] + "==")  # UTF-8, not \u escapes
    code, said = run(root, answer, why=why)
    assert code == 0, said
    assert approvals_of(root)[0]["sha256"] == ""


def refused(root: Path, answer: str, **flags) -> str:
    before = approvals_file.approvals(root)
    code, said = run(root, answer, **flags)
    assert code == 1 and approvals_file.approvals(root) == before, said  # nothing recorded
    assert said.startswith("Not approved: ") and said.count("\n") == 1  # one sentence
    return said


def test_no_trusted_key_refuses(tmp_path):
    root = project(tmp_path)  # no approvers.json at all
    assert "No approver is trusted for DevOS" in refused(root, answer_of(DEVOS, payload()))
    root = project(tmp_path / "other", trust_file(DEVOS, via="Elsewhere"))
    assert "No approver is trusted for DevOS" in refused(root, answer_of(DEVOS, payload()))


def test_a_key_that_is_no_key_trusts_nobody(tmp_path):
    """approvers.json names a DevOS entry, but no 32-byte key in standard base64: nobody is trusted."""
    bad = [{"via": "DevOS", "key": "not base64!"}, {"via": "DevOS", "key": base64.b64encode(b"short").decode()}]
    root = project(tmp_path, json.dumps({"approvers": bad}))
    assert "No approver is trusted for DevOS" in refused(root, answer_of(DEVOS, payload()))


def test_a_key_the_agent_wrote_into_the_working_tree_is_trusted_by_nobody(tmp_path):
    root = project(tmp_path, trust_file(DEVOS))
    (root / approvers.APPROVERS).write_text(trust_file(DEVOS, AGENT))  # not committed
    said = refused(root, answer_of(AGENT, payload()))
    assert "signature is not from an approver trusted for DevOS" in said


def test_a_trust_file_committed_without_the_owners_approval_trusts_nobody(tmp_path):
    root = project(tmp_path, trust_file(AGENT), approve_trust=False)  # e.g. committed with --no-verify
    said = refused(root, answer_of(AGENT, payload()))
    assert "approvers.json as committed is not approved by the product owner" in said


def test_the_key_crissp_init_wrote_for_a_signed_baseline_is_trusted_for_approve_too(tmp_path):
    """crissp init --trust DevOS=<key> writes approvers.json and vouches for it as crissp's own: DevOS's yes to a
    later gate change is checked with that same key, in that same file."""
    root = tmp_path
    git(root, "init", "-q")
    (root / "pyproject.toml").write_text('[tool.ruff.lint]\nselect = ["S"]\n')
    before = gatekeep.gate_files(root)
    (root / approvers.APPROVERS).parent.mkdir(parents=True)
    (root / approvers.APPROVERS).write_text(json.dumps({"approvers": [{"via": "DevOS", "key": key(DEVOS)}]}))
    assert gatekeep.vouch(root, before, "crissp init") == [approvers.APPROVERS]
    assert gatekeep.trusted(root) == [("DevOS", key(DEVOS))]
    git(root, "add", "-A")
    git(root, "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-q", "-m", "start")
    (root / "pyproject.toml").write_bytes(GATE)
    code, said = run(root, answer_of(DEVOS, payload()))
    assert code == 0, said


def test_the_trust_file_itself_is_never_approved_with_a_signed_answer(tmp_path):
    root = project(tmp_path, trust_file(DEVOS))
    (root / approvers.APPROVERS).write_text(trust_file(DEVOS, AGENT))
    files = [(approvers.APPROVERS, (root / approvers.APPROVERS).read_bytes())]
    answer = answer_of(
        DEVOS,
        payload(files={approvers.APPROVERS: gatekeep.sha(files[0][1])}, approval=gatekeep.asked.code(files, WHY)),
    )
    assert "never with a signed answer" in refused(root, answer, files=(approvers.APPROVERS,))
    assert gatekeep.gate_of(approvers.APPROVERS)  # and changing it is a gate change: the owner's own yes


def test_a_bad_signature_refuses(tmp_path):
    root = project(tmp_path, trust_file(DEVOS))
    head = answer_of(DEVOS, payload()).split(".")[0]
    other = answer_of(DEVOS, payload(why="another reason")).split(".")[1]
    assert "signature is not from an approver trusted" in refused(root, f"{head}.{other}")
    assert "signature is not from an approver trusted" in refused(root, answer_of(AGENT, payload()))


@pytest.mark.parametrize("answer", ["", "no-dot", "a+b.c", "abc.d/e", "a$.b", "abcde.f"])
def test_what_is_no_signed_answer_refuses(tmp_path, answer):
    root = project(tmp_path, trust_file(DEVOS))
    if not answer:
        code, said = run(root, answer)
        assert code == 2 and said.startswith("usage: crissp approve")  # the flags belong together
        return
    assert "is not a signed answer" in refused(root, answer)


@pytest.mark.parametrize(
    "data",
    [
        b"not json",
        json.dumps(payload(), indent=1).encode(),  # not canonical: whitespace
        json.dumps(payload()).encode(),  # not canonical: ", " and ": "
        json.dumps(payload(), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        .encode()
        .replace(b"ruff", b"\\u0072uff"),  # not canonical: an escape where the character itself belongs
        signed.canonical({k: v for k, v in payload().items() if k != "at"}),  # a field missing
        signed.canonical(payload(files=["pyproject.toml"])),
        signed.canonical(payload(files={"pyproject.toml": 1})),
        signed.canonical(payload(by=None)),
        signed.canonical(payload(project="another")),  # a field crissp does not know
        b"[1]",
    ],
)
def test_a_payload_that_is_not_canonical_json_with_every_field_refuses(tmp_path, data):
    root = project(tmp_path, trust_file(DEVOS))
    assert "payload is not canonical JSON" in refused(root, answer_of(DEVOS, data))


def test_a_file_changed_after_the_answer_refuses(tmp_path):
    root = project(tmp_path, trust_file(DEVOS))
    answer = answer_of(DEVOS, payload())
    (root / "pyproject.toml").write_text("[tool.ruff.lint]\nselect = []\n")  # the agent loosens it further
    assert "pyproject.toml is not what was approved in DevOS: it changed" in refused(root, answer)


def test_other_files_another_reason_person_or_platform_refuse(tmp_path):
    root = project(tmp_path, trust_file(DEVOS))
    (root / "ruff.toml").write_text("[lint]\n")
    answer = answer_of(DEVOS, payload())
    assert "approves other files (pyproject.toml)" in refused(root, answer, files=("pyproject.toml", "ruff.toml"))
    assert "approves another reason" in refused(root, answer, why="something else")
    assert f"was given by {BY}, not by Someone <s@example.org> (--by)" in refused(
        root, answer, by="Someone <s@example.org>"
    )
    both = [*json.loads(trust_file(DEVOS))["approvers"], *json.loads(trust_file(DEVOS, via="Elsewhere"))["approvers"]]
    root2 = project(tmp_path / "two", json.dumps({"approvers": both}))
    assert "was given via DevOS, not via Elsewhere" in refused(root2, answer, via="Elsewhere")


def test_another_approval_id_refuses(tmp_path):
    root = project(tmp_path, trust_file(DEVOS))
    said = refused(root, answer_of(DEVOS, payload(approval="A-00000000")))
    assert f"approves A-00000000, but crissp asks {payload()['approval']}" in said


@pytest.mark.parametrize(
    ("at", "why"),
    [
        ("2026-12-06T10:06:00+00:00", "is in the future"),
        ("2026-12-05T09:59:59+00:00", "expired"),
        ("2026-12-06T09:55:00", "not an ISO time with its zone"),
        ("yesterday", "not an ISO time with its zone"),
    ],
)
def test_an_answer_from_the_future_too_old_or_without_a_zone_refuses(tmp_path, at, why):
    root = project(tmp_path, trust_file(DEVOS))
    assert why in refused(root, answer_of(DEVOS, payload(at=at)))


def test_a_little_clock_skew_and_another_zone_are_fine(tmp_path):
    root = project(tmp_path, trust_file(DEVOS))
    code, said = run(root, answer_of(DEVOS, payload(at="2026-12-06T11:04:00+01:00")))  # 4 minutes ahead
    assert code == 0, said
    assert approvals_of(root)[0]["at"] == "2026-12-06T11:04:00+01:00"


def test_a_trust_file_that_is_not_one_trusts_nobody():
    assert approvers.named(None, "DevOS") == [] and approvers.named(b"not json", "DevOS") == []
    assert approvers.named(b"[1]", "DevOS") == [] and approvers.named(b'{"approvers": 1}', "DevOS") == []
    entries = [1, {"via": "DevOS", "key": 7}, {"via": "DevOS"}, {"via": "GitLab", "key": key(AGENT)}]
    good = {"via": "DevOS", "key": key(DEVOS)}
    assert approvers.named(json.dumps({"approvers": [*entries, good]}).encode(), "DevOS") == [key(DEVOS)]


def test_the_command_line_takes_the_platforms_flags(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(gatekeep, "approve", lambda root, files, why, **kw: calls.append((files, why, kw)) or 0)
    argv = ["pyproject.toml", "--why", WHY, "--by", BY, "--via", "DevOS", "--answer", "x.y"]
    assert gatekeep.main(argv, tmp_path) == 0
    assert calls == [
        (["pyproject.toml"], WHY, {"yes": gatekeep.Yes(platform={"by": BY, "via": "DevOS", "answer": "x.y"})})
    ]


def test_some_of_the_platforms_flags_without_the_rest_is_a_usage_error(tmp_path):
    root = project(tmp_path, trust_file(DEVOS))
    out = io.StringIO()
    assert gatekeep.approve(root, ["pyproject.toml"], WHY, gatekeep.Yes(platform={"via": "DevOS"}), out=out) == 2
    assert "--by" in out.getvalue() and approvals_file.approvals(root) == approvals_of(root, approvers.APPROVERS)
    assert gatekeep.main(["pyproject.toml", "--why", WHY, "--via", "DevOS"], root) == 2


def test_without_a_clock_given_it_checks_against_now(tmp_path):
    root = project(tmp_path, trust_file(DEVOS))
    at = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
    out = io.StringIO()
    answer = answer_of(DEVOS, payload(at=at))
    assert (
        gatekeep.approve(
            root, ["pyproject.toml"], WHY, gatekeep.Yes(platform={"by": BY, "via": "DevOS", "answer": answer}), out=out
        )
        == 0
    )
