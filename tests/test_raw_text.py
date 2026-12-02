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

from example_device.raw_text import RECORDS_FILE, SHIFTLIST_DIR, write_raw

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
    for name in (RECORDS_FILE,):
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
