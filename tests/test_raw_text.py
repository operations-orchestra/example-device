"""Anonymizer dev-plan step 11: the toy experiment's raw records.

``write_raw`` turns the Record's free-text entries back into what a source would hand the
anonymizer: a ``RawRecord`` with an author and personal names in the text, all invented and
taken from a synthetic ``*.example.yaml`` people file. It also writes a synthetic shift list
that says who held each role when, and (Q20) the names it inserted, as audit marks.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from example_device.raw_text import MARKS_FILE, RECORDS_FILE, SHIFTLIST_DIR, write_raw

PEOPLE = """\
101: {familyname: Doe, givenname: Jane, emails: [jdoe@example.org], logins: [jdoe]}
102: {familyname: Yu, givenname: Li Hua, emails: [lihua.yu@example.org], logins: [lyu]}
103: {familyname: Haddad, givenname: Mohammad, emails: [mhaddad@example.org], logins: [mhaddad]}
104: {familyname: van der Berg, givenname: Pieter, emails: [pvdberg@example.org], logins: [pvanderb]}
105: {familyname: Ellis, givenname: Mark, emails: [mark.ellis@example.org], logins: [mellis]}
"""
OVERLAY = "103: {nicknames: [Mo]}\n"


@pytest.fixture(scope="module")
def people_files(tmp_path_factory):
    d = tmp_path_factory.mktemp("people")
    (d / "people.example.yaml").write_text(PEOPLE)
    (d / "people.overlay.example.yaml").write_text(OVERLAY)
    return d / "people.example.yaml", d / "people.overlay.example.yaml"


@pytest.fixture(scope="module")
def raw(tiny, people_files, tmp_path_factory):
    out = tmp_path_factory.mktemp("raw")
    result = write_raw(tiny["db"], out, *people_files)
    records = [json.loads(l) for l in (out / RECORDS_FILE).read_text(encoding="utf-8").splitlines()]
    return {"out": out, "result": result, "records": records}


def _text_entries(db):
    import sqlite3
    with sqlite3.connect(db) as c:
        rows = c.execute("SELECT id, source, t_start, known_at, payload FROM entry ORDER BY id").fetchall()
    return [(i, s, t, k, json.loads(p)) for i, s, t, k, p in rows if "text" in json.loads(p)]


def _names():
    people = yaml.safe_load(PEOPLE)
    return {pid: p for pid, p in people.items()}


# --- box 1: synthetic raw records with names from people.example.yaml ---

def test_one_raw_record_per_text_entry_keeping_its_text(tiny, raw):
    entries = _text_entries(tiny["db"])
    assert len(raw["records"]) == len(entries) == raw["result"]["records"]
    for (eid, source, t, known, payload), r in zip(entries, raw["records"]):
        assert (r["native_id"], r["source"], r["t_event"], r["t_recorded"]) == (str(eid), source, t, known)
        assert payload["text"] in r["text"]
        assert set(r) == {"source", "native_id", "t_event", "t_recorded", "fields", "text", "author",
                          "parts", "attachments"}


def test_authors_and_names_come_from_the_people_file(raw):
    people = _names()
    forms = set()
    for p in people.values():
        forms |= {f"{p['givenname']} {p['familyname']}", *p["logins"]}
    assert {r["author"] for r in raw["records"]} <= forms
    full = [f"{p['givenname']} {p['familyname']}" for p in people.values()]
    with_name = [r for r in raw["records"] if any(n in r["text"] for n in full)]
    assert len(with_name) >= len(raw["records"]) // 5


def test_the_shift_list_names_the_author_in_the_role_the_record_gives(tiny, raw):
    people = _names()
    by_name = {f"{p['givenname']} {p['familyname']}": pid for pid, p in people.items()}
    by_name |= {l: pid for pid, p in people.items() for l in p["logins"]}
    shifts = []
    for f in sorted((raw["out"] / SHIFTLIST_DIR).glob("*.yaml")):
        s = yaml.safe_load(f.read_text())
        assert s["timezone"] == "UTC"
        t0, t1 = (int(datetime.fromisoformat(s[k]).replace(tzinfo=timezone.utc).timestamp()) for k in ("start", "end"))
        shifts.append((t0, t1, s["crew"]))
    roles = {str(e[0]): e[4]["author_role"] for e in _text_entries(tiny["db"])}
    for r in raw["records"]:
        pid = by_name[r["author"]]
        held = {role for t0, t1, crew in shifts if t0 <= r["t_recorded"] <= t1
                for post in crew if pid in post["people"] for role in post["roles"]}
        assert roles[r["native_id"]] in held


def test_same_seed_gives_the_same_raw_records(tiny, raw, people_files, tmp_path):
    write_raw(tiny["db"], tmp_path, *people_files)
    for name in (RECORDS_FILE, MARKS_FILE):
        assert (tmp_path / name).read_bytes() == (raw["out"] / name).read_bytes()
    a = sorted(p.name for p in (raw["out"] / SHIFTLIST_DIR).iterdir())
    assert a == sorted(p.name for p in (tmp_path / SHIFTLIST_DIR).iterdir())


@pytest.mark.parametrize("name", ["people.yaml", "people.overlay.yaml", "staff.yaml"])
def test_only_synthetic_example_files_are_read(tiny, tmp_path, name):
    path = tmp_path / name
    path.write_text(PEOPLE)
    with pytest.raises(ValueError, match="example.yaml"):
        write_raw(tiny["db"], tmp_path / "out", path)
    assert not (tmp_path / "out").exists()


def test_synth_with_people_writes_the_raw_records(people_files, tmp_path, capsys):
    from orchestra_cli import main
    assert main(["synth", "--out", str(tmp_path), "--people", str(people_files[0]),
                 "--overlay", str(people_files[1])]) == 0
    assert (tmp_path / RECORDS_FILE).is_file() and (tmp_path / SHIFTLIST_DIR).is_dir()
    assert "raw records" in capsys.readouterr().out


# --- box 2: the inserted names, written as audit marks in the audit's JSONL format (Q20) ---

def _marks(raw):
    return [json.loads(l) for l in (raw["out"] / MARKS_FILE).read_text(encoding="utf-8").splitlines()]


def _strings(value, path="/fields"):
    """(JSON Pointer, string) for every string value in ``value``, as the audit walks fields."""
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(v, f"{path}/{k.replace('~', '~0').replace('/', '~1')}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _strings(v, f"{path}/{i}")


def _record_strings(r):
    return [("/text", r["text"]), *_strings(r["fields"])]


def test_one_marks_line_per_string_in_the_audit_format(raw):
    marks = _marks(raw)
    assert [(m["source"], m["native_id"], m["path"]) for m in marks] == [
        (r["source"], r["native_id"], p) for r in raw["records"] for p, _ in _record_strings(r)]
    assert all(set(m) == {"source", "native_id", "path", "marked", "wrongly_replaced"} for m in marks)
    assert all(m["wrongly_replaced"] == [] for m in marks)
    assert sum(len(m["marked"]) for m in marks) == raw["result"]["names"] + raw["result"]["phones"]
    assert raw["result"]["names"] > 0


def _by_path(raw):
    strings = {(r["native_id"], p): s for r in raw["records"] for p, s in _record_strings(r)}
    return [(m, strings[m["native_id"], m["path"]]) for m in _marks(raw)]


def test_every_mark_occurs_as_a_whole_word_in_its_raw_string(raw):
    for m, text in _by_path(raw):
        for name in m["marked"]:
            assert re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text), (name, text)


def test_no_name_is_left_unmarked(raw):
    people = _names()
    words = {w for p in people.values() for w in (p["givenname"], *p["familyname"].split(), *p["logins"])} - {"van", "der"}
    words |= {"Mo"}
    for m, text in _by_path(raw):
        for name in sorted(m["marked"], key=len, reverse=True):
            text = text.replace(name, "")
        assert not [w for w in words if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text)], (m, text)


def test_the_mix_holds_the_cases_the_audit_must_see(tiny, people_files, tmp_path):
    """Over a few seeds: off-shift people, typos, e-mails, nicknames, a sentence-initial name."""
    from example_device.raw_text import raw_records
    kinds = set()
    for seed in range(5):
        records, marks, _, _ = raw_records(tiny["db"], *people_files, seed=seed)
        for r, m in zip(records, marks):
            text, m = r["text"], m["/text"]
            kinds |= {"email" for n in m if "@" in n} | {"nickname" for n in m if n == "Mo"}
            kinds |= {"initial" for n in m if f". {n} " in text}
            kinds |= {"typo" for n in m if "@" not in n and n not in {
                f for p in _names().values()
                for f in (f"{p['givenname']} {p['familyname']}", p["givenname"], p["familyname"], *p["logins"], "Mo")}}
    assert kinds == {"email", "nickname", "initial", "typo"}


# --- anonymizer step 17, box 1: phone numbers inserted and written as audit marks (Q44, Q45) ---

PHONE = re.compile(r"\+?[\d(][\d ()./-]*\d")


def _phones(marked):
    return [m for m in marked if any(c.isdigit() for c in m) and "@" not in m]


def test_some_records_hold_phone_numbers_and_each_is_marked(raw):
    marks = _marks(raw)
    phones = [p for m in marks for p in _phones(m["marked"])]
    assert all(m["path"] == "/text" for m in marks if _phones(m["marked"]))
    assert phones and raw["result"]["phones"] == len(phones)
    texts = {r["native_id"]: r["text"] for r in raw["records"]}
    for m in marks:
        for p in _phones(m["marked"]):
            r = {"text": texts[m["native_id"]]}
            assert PHONE.fullmatch(p), p
            assert re.search(rf"(?<![\w+]){re.escape(p)}(?!\w)", r["text"]), (p, r["text"])


def test_the_phone_mix_holds_every_form_the_pattern_must_see(tiny, people_files):
    """Over a few seeds: Swiss and French international, Swiss national, 00 prefix, an extension after a cue."""
    from example_device.raw_text import raw_records
    forms = set()
    for seed in range(5):
        records, marks, _, _ = raw_records(tiny["db"], *people_files, seed=seed)
        for r, m in zip(records, marks):
            for p in _phones(m["/text"]):
                forms |= {"+41" for _ in [p] if p.startswith("+41")} | {"+33" for _ in [p] if p.startswith("+33")}
                forms |= {"0041" for _ in [p] if p.startswith("0041")}
                forms |= {"national" for _ in [p] if re.match(r"\(?0\d\d\)?[ ./-]", p)}
                if p.isdigit() and len(p) <= 6:
                    assert re.search(rf"\b(?:tel|phone|call|ext|mobile)\b\.?:?\s*{p}\b", r["text"], re.I), r["text"]
                    forms.add("extension")
    assert forms == {"+41", "+33", "0041", "national", "extension"}


def test_phone_numbers_leave_the_inserted_names_unchanged(tiny, people_files, monkeypatch):
    """Phones draw from their own random stream, so the names a seed inserts stay the same."""
    from example_device import raw_text
    with_phones = raw_text.raw_records(tiny["db"], *people_files)
    monkeypatch.setattr(raw_text, "PHONE_RATE", 0.0)
    without = raw_text.raw_records(tiny["db"], *people_files)
    assert [{k: [n for n in v if n not in _phones(v)] for k, v in m.items()} for m in with_phones[1]] == without[1]
    assert all(not _phones(v) for m in without[1] for v in m.values())


# --- anonymizer step 26, box 2: names in field values, written as marks with their path ---

def test_some_records_give_names_in_fields_some_nested(raw):
    with_fields = [r for r in raw["records"] if r["fields"]]
    assert 0 < len(with_fields) < len(raw["records"])
    marked = {(m["native_id"], m["path"]) for m in _marks(raw) if m["path"] != "/text" and m["marked"]}
    assert marked and any(p.count("/") > 2 for _, p in marked)          # a nested field
    assert any(not m["marked"] for m in _marks(raw) if m["path"] != "/text")   # a field with no name


def test_field_values_name_people_the_ways_people_write_them(tiny, people_files):
    """Over a few seeds: full, given and family names, logins and nicknames as field values."""
    from example_device.raw_text import raw_records
    people = _names()
    seen = set()
    for seed in range(15):
        _, marks, _, _ = raw_records(tiny["db"], *people_files, seed=seed)
        names = {n for m in marks for p, v in m.items() if p != "/text" for n in v}
        for p in people.values():
            seen |= {"full" for n in names if n == f"{p['givenname']} {p['familyname']}"}
            seen |= {"given" for n in names if n == p["givenname"]} | {"family" for n in names if n == p["familyname"]}
            seen |= {"login" for n in names if n in p["logins"]}
        seen |= {"nickname" for n in names if n == "Mo"}
    assert seen == {"full", "given", "family", "login", "nickname"}


def test_names_in_fields_leave_the_names_in_the_text_unchanged(tiny, people_files, monkeypatch):
    """Fields draw from their own random stream, so the text a seed writes stays the same."""
    from example_device import raw_text
    with_fields = raw_text.raw_records(tiny["db"], *people_files)
    monkeypatch.setattr(raw_text, "FIELD_RATE", 0.0)
    without = raw_text.raw_records(tiny["db"], *people_files)
    assert [r["text"] for r in with_fields[0]] == [r["text"] for r in without[0]]
    assert [m["/text"] for m in with_fields[1]] == [m["/text"] for m in without[1]]
    assert all(r["fields"] == {} for r in without[0]) and all(list(m) == ["/text"] for m in without[1])
