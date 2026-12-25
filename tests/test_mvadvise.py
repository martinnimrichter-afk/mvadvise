# -*- coding: utf-8 -*-
"""No test touches the network, the `claude` binary or the user's config."""
import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import mvadvise as m  # noqa: E402

REAL = {f: getattr(m, f) for f in ("ask_claude", "ask_ollama", "list_ollama")}


@pytest.fixture(autouse=True)
def _offline(monkeypatch, tmp_path):
    def forbidden(*a, **k):
        raise AssertionError("a test must not call a paid API")
    for f in REAL:
        monkeypatch.setattr(m, f, forbidden)
    monkeypatch.setattr(m.urllib.request, "urlopen", forbidden)
    monkeypatch.setattr(m, "CONFIG", tmp_path / "no-config.json")
    monkeypatch.setattr(m, "LOG", tmp_path / "log.jsonl")
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)


def _transcript(tmp_path, *rows):
    p = tmp_path / "s.jsonl"
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    return p


def _user(content, **k):
    return {"type": "user", "message": {"role": "user", "content": content}, **k}


def _claude(*blocks):
    return {"type": "assistant", "message": {"role": "assistant", "content": list(blocks)}}


def text(t):
    return {"type": "text", "text": t}


def call(**v):
    return {"type": "tool_use", "id": "1", "name": "Bash", "input": v}


def result(t):
    return {"type": "tool_result", "tool_use_id": "1", "content": t}


def _boundary(head, tail):
    return {"type": "system", "subtype": "compact_boundary",
            "compactMetadata": {"preservedSegment": {"headUuid": head, "tailUuid": tail, "anchorUuid": "S"}}}


# ---------------------------------------------------------------- transcript
def test_after_compaction_summary_and_preserved_tail_are_kept(tmp_path):
    """Real order in the file: the preserved segment is BEFORE the boundary, the summary after it."""
    p = _transcript(tmp_path, _user("STALE task", uuid="1"), _claude(text("KEPT start")) | {"uuid": "2"},
                    _user("KEPT question", uuid="3"), _boundary("2", "3"),
                    _user("SUMMARY of work", isCompactSummary=True, uuid="S"), _claude(text("going on")), _user("new task"))
    h = m.condense(p)
    assert "STALE" not in h
    order = [h.index(x) for x in ("SUMMARY of work", "KEPT start", "KEPT question", "going on", "new task")]
    assert order == sorted(order)


def test_two_compactions_duplicate_nothing(tmp_path):
    p = _transcript(tmp_path, _user("A", uuid="1"), _boundary("1", "1"), _user("SUM1", isCompactSummary=True, uuid="4"),
                    _user("TAIL1", uuid="5"), _boundary("5", "5"), _user("SUM2", isCompactSummary=True, uuid="6"), _user("NEXT"))
    h = m.condense(p)
    assert "SUM1" not in h and [h.count(x) for x in ("SUM2", "TAIL1", "NEXT")] == [1, 1, 1]


def test_freshly_written_file_is_visible_in_full(tmp_path):
    code = "\n".join(f"line_{i} = {i}" for i in range(700))
    assert "line_350 = 350" in m.condense(_transcript(tmp_path, _user("task"), _claude(call(command=code))))


def test_older_segments_are_shortened_before_newer_ones(tmp_path):
    def dump(i):
        return _user([result(f"S{i} " + "x" * 6000 + f" MIDDLE{i} " + "x" * 6000)])
    h = m.condense(_transcript(tmp_path, _user("task"), *[dump(i) for i in range(20)], _user("LAST message")), limit=80000)
    assert len(h) <= 80500 and "MIDDLE19" in h and "MIDDLE2 " not in h and "S2 " in h and "LAST message" in h


def test_over_the_limit_the_first_and_the_last_stay(tmp_path):
    p = _transcript(tmp_path, _user("FIRST task"), *[_claude(text(f"step {i} " + "y" * 900)) for i in range(200)], _user("LAST one"))
    h = m.condense(p, limit=30000)
    assert len(h) <= 30500 and all(x in h for x in ("FIRST task", "LAST one", "step 199")) and "step 50 " not in h


def test_reminders_and_thinking_are_left_out(tmp_path):
    p = _transcript(tmp_path, _user("hello <system-reminder>HIDDEN</system-reminder> world"),
                    _claude({"type": "thinking", "thinking": "THOUGHT"}, text("answer")))
    h = m.condense(p)
    assert "hello" in h and "world" in h and "HIDDEN" not in h and "THOUGHT" not in h


def _queued(prompt, kind="human", mode="prompt"):
    return {"type": "attachment", "attachment": {"type": "queued_command", "commandMode": mode, "prompt": prompt, "origin": {"kind": kind}}}


def test_messages_typed_while_claude_works_are_included(tmp_path):
    p = _transcript(tmp_path, _user("task"), _queued("DO NOT touch production"), _queued([text("and use TABS")]),
                    _user("yes"), _queued("yes"), {"type": "attachment", "attachment": {"type": "other", "prompt": "NOISE"}},
                    _queued("BUILD done", "task-notification", "task-notification"), _user("AGENT says yes", origin={"kind": "peer"}))
    h = m.condense(p)
    assert "## USER\nDO NOT touch production" in h and "## USER\nand use TABS" in h and h.count("## USER\nyes") == 2 and "NOISE" not in h
    # neither a notification nor another agent speaks for the user
    assert "## SYSTEM\nBUILD done" in h and "## SYSTEM\nAGENT says yes" in h


@pytest.mark.parametrize("secret", [
    "sk-ant-api03-" + "a1B2" * 10, "ghp_" + "A1b2" * 9, "123456789:" + "AAbbCCdd1" * 4,
    "eyJhbGciOiJI." + "eyJzdWIiOiIx" + "." + "SflKxwRJSMeKKF2QT4", "Bearer " + "abcDEF123" * 4,
    'password = "Not-a-real-1"', "SECRET=Not-a-real-1", '"api_key": "Not-a-real-1"',
    "AWS_SECRET_ACCESS_KEY=Not-a-real-1", "postgres://admin:Not-a-real-1@db/x", "Authorization: Basic Not-a-real-1"])
def test_secrets_are_removed_from_the_transcript(tmp_path, secret):
    h = m.condense(_transcript(tmp_path, _user([result(f"value {secret} end")])))
    assert secret.split()[-1].strip('"') not in h and "[REDACTED]" in h and "end" in h


# ---------------------------------------------------------------- guard
@pytest.mark.parametrize("line", ["write to jane@example.com", "call +420 777 123 456", "call +1 (555) 010-1234",
                                  "call 555-010-1234", "call 777123456",
                                  "777-123-456", "777.123.456", "tel:777123456", "Tel.:777 123 456", "777 12 34 56",
                                  "777 123 456/777 123 457", "0901 123 456", "tel:+420777123456",
                                  "password: Ab,cdefghij9", "password: x", "AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI",
                                  "postgres://admin:S3cretPw9@db:5432/x", "Authorization: Basic QWxhZGRpbjpvcGVu",
                                  "sk_live_" + "a1B2" * 5, "glpat-" + "a1B2" * 5, "heslo je Tajne1234", "heslo Tajne1234",
                                  "the password is Made1234", "password: onlyletters", 'password: str = "onlyletters"',
                                  "SECRET=onlyletters", "pwd=x1", "BOT_TOKEN=onlyletters", '"token": "abc123def"', "api_key=AbCdEfGhIj", "password = 'Made(1)'",
                                  "login admin / Made1234", "key sk-ant-api03-" + "a1B2" * 10])
def test_personal_data_is_found_without_any_configuration(line):
    assert m.personal_data("first line\n" + line, m.load_config()["guard"])


@pytest.mark.parametrize("line", ["Jane Doe has a question", "Doe, Jane", "the desk of JANE DOE.", "Jose Garcia called", "see jane_doe.md"])
def test_names_from_the_file_are_found(tmp_path, line):
    f = tmp_path / "names.txt"
    f.write_text("# staff\nJane Doe\nJosé García  # accent and case do not matter\n", encoding="utf-8")
    assert m.personal_data(line, {"names_file": str(f)}) == ["a name from your names file"]


def test_an_ordinary_brief_passes(tmp_path):
    f = tmp_path / "names.txt"
    f.write_text("Jane Doe\n", encoding="utf-8")
    brief = "The table has 1,087 tests, commit 51235f2, port 5080, 2026-12-24, version 1.2.3, 165 USD; janedoes is a word."
    more = ("max_tokens=4000, tokens: 1200, prompt_tokens=100; glm-5.4 / kimi-k3.1-pro; the secrets stay in the vault; "
            "password reset flow; 2026-12-25 17:46:21; 192.168.1.20:5080; http://localhost:5080/users; login page / logout page; "
            "Authorization header is missing; run 1234567890123")
    code = ('"api_key_env": "OLLAMA_API_KEY"; token = get_token(); password_hash = hash(pw); secret_key: from env; password=None, x; '
            "Authorization: checked in middleware; the token: refreshed hourly; if password == stored: ...; max_token = 5; "
            'api_key: str = ""; def login(user: str, password: str) -> bool; access_token expires after 60 minutes')
    for t in (brief, more, code, (ROOT / "examples" / "brief.md").read_text(encoding="utf-8")):
        assert m.personal_data(t, {"names_file": str(f)}) == []


@pytest.mark.parametrize("unit", ["a", "a.", "A_", "secret_", "PASSWORD", "login ", "777 ", "://a:", " "])
def test_long_text_does_not_stall_the_patterns(unit):
    t0 = time.time()
    m.personal_data(unit * (60_000 // len(unit)), {})
    assert time.time() - t0 < 3


def test_extra_patterns(tmp_path):
    guard = {"extra_patterns": {"customer number": r"\bCUST-\d{4}\b"}}
    assert m.personal_data("see CUST-1234", guard) == ["customer number"] and m.personal_data("see CUST-12", guard) == []


@pytest.mark.parametrize("guard", [{"names_file": "Z:/missing/names.txt"}, {"extra_patterns": {"broken": "("}}, "empty"])
def test_a_check_that_cannot_run_blocks_sending(tmp_path, guard):
    if guard == "empty":
        (tmp_path / "names.txt").write_text("# nothing\n", encoding="utf-8")
        guard = {"names_file": str(tmp_path / "names.txt")}
    assert "check failed" in m.personal_data("harmless text", guard)[0]


# ---------------------------------------------------------------- consultation
def _advisers(monkeypatch, claude=lambda p: "CLAUDE ADVICE", ollama=lambda p, mod: f"ADVICE {mod}"):
    seen = {"claude": [], "ollama": []}
    monkeypatch.setattr(m, "ask_claude", lambda p, mod, t: (seen["claude"].append(p), claude(p))[1])
    monkeypatch.setattr(m, "ask_ollama", lambda p, mod, cfg, t: (seen["ollama"].append(p), ollama(p, mod))[1])
    monkeypatch.setattr(m, "list_ollama", lambda cfg: ["kimi-k3", "glm-5.4", "other-1"])
    return seen


def test_ollama_gets_neither_history_nor_attachments(monkeypatch, tmp_path):
    seen = _advisers(monkeypatch)
    r = m.consult("BRIEF", _transcript(tmp_path, _user("PRIVATE HISTORY")),
                  attachments={"change.diff": "ATTACHED password: Not-a-real-1"})
    assert seen["ollama"] == ["BRIEF", "BRIEF"]
    assert all(x in seen["claude"][0] for x in ("PRIVATE HISTORY", "ATTACHED", "BRIEF")) and "Not-a-real-1" not in seen["claude"][0]
    assert {n: v["text"] for n, v in r.items()} == {
        "Claude": "CLAUDE ADVICE", "kimi-k3": "ADVICE kimi-k3", "glm-5.4": "ADVICE glm-5.4"}


def test_personal_data_in_the_brief_stops_only_ollama(monkeypatch, tmp_path):
    seen = _advisers(monkeypatch)
    r = m.consult("mail jane@example.com about it", _transcript(tmp_path, _user("x")))
    assert seen["ollama"] == [] and r["Claude"]["text"] == "CLAUDE ADVICE"
    assert "e-mail" in r["Ollama Cloud"]["error"] and "jane" not in r["Ollama Cloud"]["error"]


def test_without_an_ollama_key_claude_still_answers(monkeypatch, tmp_path):
    _advisers(monkeypatch)
    monkeypatch.setattr(m, "list_ollama", REAL["list_ollama"])
    r = m.consult("BRIEF", _transcript(tmp_path, _user("x")))
    assert r["Claude"]["text"] == "CLAUDE ADVICE" and "OLLAMA_API_KEY" in r["Ollama Cloud"]["error"]


def test_a_slow_and_a_failing_model_do_not_hold_up_the_rest(monkeypatch, tmp_path):
    def ollama(p, mod):
        if mod == "glm-5.4":
            raise RuntimeError("HTTP 500")
        time.sleep(5)
    _advisers(monkeypatch, ollama=ollama)
    monkeypatch.setattr(m, "OLLAMA_TIMEOUT_S", 0.3)
    t0 = time.time()
    r = m.consult("BRIEF", _transcript(tmp_path, _user("x")))
    assert time.time() - t0 < 3 and r["Claude"]["text"] == "CLAUDE ADVICE"
    assert "no answer within" in r["kimi-k3"]["error"] and "500" in r["glm-5.4"]["error"]


def test_the_log_holds_no_text(monkeypatch, tmp_path):
    _advisers(monkeypatch)
    m.consult("BRIEF-XYZ", _transcript(tmp_path, _user("HISTORY-XYZ")))
    log = m.LOG.read_text(encoding="utf-8")
    assert "XYZ" not in log and "ADVICE" not in log and json.loads(log)["models"]["Claude"]["ok"] is True


def test_no_claude_answer_is_an_error(monkeypatch, tmp_path, capsys):
    def fail(p):
        raise RuntimeError("limit")
    _advisers(monkeypatch, claude=fail)
    b = tmp_path / "brief.md"
    b.write_text("BRIEF", encoding="utf-8")
    code = m.main(["--brief", str(b), "--transcript", str(_transcript(tmp_path, _user("x")))])
    assert code == 1 and "DID NOT RUN" in capsys.readouterr().out


def test_check_works_without_an_ollama_key(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(m, "list_ollama", REAL["list_ollama"])
    b = tmp_path / "brief.md"
    b.write_text("BRIEF", encoding="utf-8")
    assert m.main(["--brief", str(b), "--check"]) == 0
    out = capsys.readouterr().out
    assert "models: fable, Ollama Cloud not available" in out and "OLLAMA_API_KEY" in out


# ---------------------------------------------------------------- models and config
def test_claude_runs_without_tools_and_without_the_old_advisor(monkeypatch):
    seen = {}

    def run(cmd, **k):
        seen.update(cmd=cmd, stdin=k["input"], role=Path(cmd[cmd.index("--system-prompt-file") + 1]).read_text(encoding="utf-8"))
        out = json.dumps({"result": "ok", "modelUsage": {"claude-fable-5-2": {}}})
        return type("P", (), {"returncode": 0, "stderr": "", "stdout": out})()
    monkeypatch.setattr(m.shutil, "which", lambda x: "claude")
    monkeypatch.setattr(m.subprocess, "run", run)
    assert REAL["ask_claude"]("PROMPT", "fable", 5) == "ok"
    c = seen["cmd"]
    # cmd.exe (the npm wrapper claude.CMD) cuts an argument at its first line break
    assert not any("\n" in x for x in c) and seen["role"] == m.ROLE
    assert json.loads(c[c.index("--settings") + 1]) == {"advisorModel": ""} and c[c.index("--tools") + 1] == ""
    assert "--no-session-persistence" in c and "PROMPT" not in c and seen["stdin"] == "PROMPT"
    with pytest.raises(RuntimeError, match="instead of opus"):
        REAL["ask_claude"]("PROMPT", "opus", 5)


def test_the_highest_version_of_every_family_is_picked():
    cfg = m.load_config()["ollama"]
    ids = ["glm-5.4", "glm-5.10", "glm-5.3-flash", "kimi-k3", "kimi-k3.1-pro", "kimi-k2.7-code"]
    assert m.pick_models(cfg, ids) == ["kimi-k3.1-pro", "glm-5.10"] and m.pick_models(cfg, ["other"]) == []


def test_ollama_request_and_key_order(monkeypatch, tmp_path):
    sent = []

    class Reply:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"choices": [{"message": {"content": " yes "}}]}'
    monkeypatch.setattr(m.urllib.request, "urlopen", lambda req, timeout: sent.append(
        (req.full_url, req.get_header("Authorization"), json.loads(req.data)["model"])) or Reply())
    (tmp_path / "k").write_text("from-file\n", encoding="utf-8")
    cfg = {**m.load_config()["ollama"], "base_url": "https://o.test/v1/", "key_file": str(tmp_path / "k")}
    assert REAL["ask_ollama"]("p", "glm-5.4", cfg, 5) == "yes"
    monkeypatch.setenv("OLLAMA_API_KEY", "from-env")
    REAL["ask_ollama"]("p", "glm-5.4", cfg, 5)
    assert sent == [("https://o.test/v1/chat/completions", f"Bearer {k}", "glm-5.4") for k in ("from-file", "from-env")]


def test_config_overrides_only_what_it_names(tmp_path):
    p = tmp_path / "c.json"
    p.write_text('{"advisor_model": "opus", "ollama": {"key_file": "x"}}', encoding="utf-8")
    c = m.load_config(p)
    assert c["advisor_model"] == "opus" and c["ollama"]["key_file"] == "x"
    assert c["ollama"]["base_url"] == m.DEFAULTS["ollama"]["base_url"] and c["guard"] == m.DEFAULTS["guard"]
    p.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError):
        m.load_config(p)


def test_the_example_config_equals_the_defaults():
    example = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
    assert {k: v for k, v in example.items() if not k.startswith("_")} == m.DEFAULTS


def test_the_hook_prints_valid_json():
    import subprocess
    out = subprocess.run([sys.executable, str(ROOT / "hook" / "session_start.py")], capture_output=True, text=True).stdout
    d = json.loads(out)["hookSpecificOutput"]
    assert d["hookEventName"] == "SessionStart" and "mvadvise" in d["additionalContext"]
