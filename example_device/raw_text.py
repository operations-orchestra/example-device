"""Raw records with invented names, for the anonymizer's toy experiment (anonymizer dev-plan step 11).

The Record holds roles, never names. To test the anonymizer, this module writes what a source
would hand it instead: one ``RawRecord`` per free-text entry of the Record, with an author and
personal names in the text. Every person comes from a synthetic ``*.example.yaml`` people file
(and its overlay); real directories are refused by name. It writes, under ``out_dir``:

  source/raw_text/records.jsonl   one RawRecord per line, in entry order
  marks.jsonl                     the names and phone numbers inserted in each string of each record
                                  (its text, then every string in its fields), as audit marks (Q20)
  source/shiftlist.example/       a synthetic shift list, in the anonymizer's format, saying who
                                  held each role when: 8-hour shifts and day-long postings (UTC)

Names are inserted the ways people write them: full name, given or family name alone, login,
e-mail, nickname, a typo, a possessive, at the start of a sentence. Most mentioned people are on
shift when the record is written; some are not, as happens in a real logbook. Some records also
give a phone number (anonymizer step 17): Swiss and French international numbers, Swiss national
ones, the ``0041`` prefix, or a short extension after a cue word. Its digits are random, so it is
nobody's number; it is marked like a name. Phones draw from their own random stream, so a seed
inserts the same names with or without them. Some records also name people in ``fields``
(anonymizer step 26): a flat or a nested field value, next to a value with no name. Fields draw
from a third stream, so the text stays the same with or without them. Every string of a record
gets a marks line, keyed by its JSON Pointer ``path`` (``/text``, ``/fields/shift/checks/0/by``).
Same Record and seed, same files.
"""
from __future__ import annotations

import json
import random
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import yaml

from aggregator import RecordStore
from utils import DAY, HOUR

from . import texts

RECORDS_FILE = "source/raw_text/records.jsonl"
MARKS_FILE = "marks.jsonl"      # beside planted.json: what was hidden in the data, not part of it
SHIFTLIST_DIR = "source/shiftlist.example"
SHIFT_S = 8 * HOUR
SHIFT_POSTS = ((texts.SHIFT_LEADER, texts.DAQ_SHIFTER), (texts.DCS_SHIFTER, texts.DQM_SHIFTER))
DAY_POSTS = ((texts.HCAL_DOC,), (texts.RUN_COORDINATOR, texts.HCAL_EXPERT))
HEADER = ("# Synthetic shift written by example_device.raw_text for the anonymizer's toy experiment.\n"
          "# Every person is invented (ids from a *.example.yaml people file).\n")

MID = ("Called {n} about it.", "Handed over to {n}.", "Discussed with {n}.",
       "Thanks to {n} for checking.", "Checked {n}'s plots.")
INITIAL = ("{n} confirmed.", "{n} will follow up.")
FORMS = (("full", 30), ("given", 15), ("family", 15), ("login", 5), ("email", 10),
         ("nickname", 10), ("typo", 15))
OFF_SHIFT = 0.25            # share of mentions naming someone not on shift
PHONE_RATE = 0.15           # share of records that give a phone number
PHONE_SENTENCES = ("Reach me at {p}.", "Call {p} if it trips again.", "On call at {p} tonight.")
EXTENSION_CUES = ("ext", "tel.", "phone:", "call", "mobile", "Tel")
FIELD_RATE = 0.2            # share of records that name someone in fields
STATUSES = ("ok", "bad", "pending", "HB done", "HE to recheck")
TEXT_PATH = "/text"


@dataclass(frozen=True)
class _Person:
    id: int
    given: str
    family: str
    logins: tuple[str, ...]
    emails: tuple[str, ...]
    nicknames: tuple[str, ...]

    @property
    def full(self) -> str:
        return f"{self.given} {self.family}"


def check_example(path: Path | str) -> Path:
    """``path``, if its name says it is synthetic (``*.example.yaml``); refuse anything else."""
    p = Path(path)
    if not p.name.endswith(".example.yaml"):
        raise ValueError(f"{p.name!r}: only synthetic *.example.yaml people files are read; "
                         "the real directory never reaches the generator")
    return p


def _people(path: Path | str, overlay: Optional[Path | str]) -> list[_Person]:
    base = yaml.safe_load(check_example(path).read_text(encoding="utf-8")) or {}
    extra = yaml.safe_load(check_example(overlay).read_text(encoding="utf-8")) or {} if overlay else {}
    unknown = set(extra) - set(base)
    if unknown:
        raise ValueError(f"{Path(overlay).name}: ids not in the people file: {sorted(unknown)}")
    if not base:
        raise ValueError(f"{Path(path).name}: no people")
    return [_Person(pid, p["givenname"], p["familyname"], tuple(p.get("logins") or ()),
                    tuple(p.get("emails") or ()), tuple((extra.get(pid) or {}).get("nicknames") or ()))
            for pid, p in sorted(base.items())]


class _Rota:
    """Who holds each role when: shift ``k`` (8 h) and day ``d`` from the calendar start."""

    def __init__(self, people: list[_Person], start: int):
        self.people, self.start = people, start

    def _at(self, i: int) -> _Person:
        return self.people[i % len(self.people)]

    def shift_crew(self, k: int) -> list[tuple[tuple[str, ...], _Person]]:
        return [(roles, self._at(k + j)) for j, roles in enumerate(SHIFT_POSTS)]

    def day_crew(self, d: int) -> list[tuple[tuple[str, ...], _Person]]:
        return [(roles, self._at(2 * d + 2 + j)) for j, roles in enumerate(DAY_POSTS)]

    def crew(self, t: int) -> list[tuple[tuple[str, ...], _Person]]:
        return self.shift_crew((t - self.start) // SHIFT_S) + self.day_crew((t - self.start) // DAY)

    def holder(self, role: str, t: int) -> _Person:
        for roles, person in self.crew(t):
            if role in roles:
                return person
        raise ValueError(f"no posting holds the role {role!r}")

    def write(self, folder: Path, days: int) -> int:
        folder.mkdir(parents=True)
        n = 0
        for d in range(days):
            day0 = self.start + d * DAY
            files = [(f"{_iso(day0)[:10]}_day.yaml", day0, day0 + DAY, self.day_crew(d))]
            files += [(f"{_iso(t0)[:10]}_{_iso(t0)[11:13]}.yaml", t0, t0 + SHIFT_S, self.shift_crew(k))
                      for k in range(3 * d, 3 * d + 3) for t0 in [self.start + k * SHIFT_S]]
            for name, t0, t1, crew in files:
                lines = [HEADER, f"start: {_iso(t0)}\n", f"end:   {_iso(t1)}\n", "timezone: UTC\n", "crew:\n"]
                for roles, p in crew:
                    lines.append(f"  - roles:  [{', '.join(roles)}]\n    people: [{p.id}]\n")
                (folder / name).write_text("".join(lines), encoding="utf-8")
                n += 1
        return n


def _iso(t: int) -> str:
    from datetime import datetime, timezone
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M")


def _typo(p: _Person, rng: random.Random) -> str:
    """The full name with two neighbouring letters swapped in its longest token of 5 or more."""
    tokens = p.full.split(" ")
    i = max(range(len(tokens)), key=lambda j: len(tokens[j]))
    tok = tokens[i]
    if len(tok) < 5:
        return p.full
    for _ in range(10):
        j = rng.randrange(1, len(tok) - 2)
        swapped = tok[:j] + tok[j + 1] + tok[j] + tok[j + 2:]
        if swapped != tok:
            tokens[i] = swapped
            return " ".join(tokens)
    return p.full


def _form(p: _Person, rng: random.Random) -> tuple[str, str]:
    """A way to write ``p``, and which one it is."""
    usable = [(f, w) for f, w in FORMS if f not in ("login", "email", "nickname")
              or getattr(p, {"login": "logins", "email": "emails", "nickname": "nicknames"}[f])]
    kind = rng.choices([f for f, _ in usable], [w for _, w in usable])[0]
    if kind == "full":
        return p.full, kind
    if kind == "given":
        return p.given, kind
    if kind == "family":
        return p.family, kind
    if kind == "login":
        return rng.choice(p.logins), kind
    if kind == "email":
        return rng.choice(p.emails), kind
    if kind == "nickname":
        return rng.choice(p.nicknames), kind
    return _typo(p, rng), kind


def _mention(form: str, kind: str, rng: random.Random) -> str:
    if kind == "email":
        return f"cc {form}."
    return rng.choice(MID + INITIAL).format(n=form)


def _d(rng: random.Random, n: int) -> str:
    return "".join(str(rng.randrange(10)) for _ in range(n))


def _phone(rng: random.Random) -> tuple[str, str]:
    """A sentence giving a random phone number, and the number as written (its audit mark)."""
    form = rng.choice(("ch", "ch0", "chbare", "ch00", "fr", "national", "slashed", "extension"))
    a, b, c = _d(rng, 3), _d(rng, 2), _d(rng, 2)
    if form == "extension":
        number = _d(rng, 5)
        return f"{rng.choice(EXTENSION_CUES)} {number}.", number
    number = {"ch": f"+41 22 {a} {b} {c}", "ch0": f"+41 (0)22 {a} {b} {c}", "chbare": f"+4122{a}{b}{c}",
              "ch00": f"0041 22 {a} {b} {c}", "fr": f"+33 4 50 {_d(rng, 2)} {b} {c}",
              "national": f"022 {a} {b} {c}", "slashed": f"076/{a}.{b}.{c}"}[form]
    return rng.choice(PHONE_SENTENCES).format(p=number), number


def _fields(name: str, rng: random.Random) -> tuple[dict, str]:
    """A ``fields`` value naming ``name``, and the path of the string that holds it."""
    status = rng.choice(STATUSES)
    shape = rng.randrange(3)
    if shape == 0:
        return {"checked_by": name, "status": status}, "/fields/checked_by"
    if shape == 1:
        return {"shift": {"checks": [{"by": name, "status": status}]}}, "/fields/shift/checks/0/by"
    return {"status": status, "contacts": ["HCAL DOC", name]}, "/fields/contacts/1"


def _paths(value: Any, path: str = "/fields") -> list[str]:
    """The JSON Pointer of every string in ``value``, in the order the anonymizer walks it."""
    if isinstance(value, str):
        return [path]
    if isinstance(value, dict):
        return [q for k, v in value.items() for q in _paths(v, f"{path}/{k.replace('~', '~0').replace('/', '~1')}")]
    if isinstance(value, list):
        return [q for i, v in enumerate(value) for q in _paths(v, f"{path}/{i}")]
    return []


def _entries(db: Path | str) -> tuple[dict[str, str], list[tuple[int, str, int, int, dict]]]:
    store = RecordStore.open(db)
    try:
        meta = store.meta()
        rows = store.entries(as_of=store.latest_known_at())
    finally:
        store.close()
    return meta, [(e.id, e.source, e.t_start, e.known_at, e.payload)
                  for e in sorted(rows, key=lambda e: e.id) if "text" in e.payload]


def raw_records(db: Path | str, people: Path | str, overlay: Optional[Path | str] = None,
                seed: Optional[int] = None) -> tuple[list[dict[str, Any]], list[dict[str, list[str]]], _Rota, int]:
    """The raw records (as dicts), the names and phone numbers inserted in each string of each
    (a dict from path to marks, ``/text`` first, then every field string), the rota, and the
    days it spans."""
    folk = _people(people, overlay)
    meta, entries = _entries(db)
    from utils import from_iso
    start = from_iso(meta["calendar_start"])
    rota = _Rota(folk, start)
    rng = random.Random(f"{meta['seed'] if seed is None else seed}:names")
    phone_rng = random.Random(f"{meta['seed'] if seed is None else seed}:phones")
    field_rng = random.Random(f"{meta['seed'] if seed is None else seed}:fields")
    records, marks = [], []
    for eid, source, t, known, payload in entries:
        author = rota.holder(payload["author_role"], known)
        author_name = author.full if not author.logins or rng.random() < 0.7 else rng.choice(author.logins)
        on = {p.id: p for _, p in rota.crew(known) if p.id != author.id}
        off = [p for p in folk if p.id not in on and p.id != author.id]
        sentences, marked = [], []
        for _ in range(rng.choices((0, 1, 2), (4, 4, 2))[0]):
            pool = off if off and (rng.random() < OFF_SHIFT or not on) else list(on.values())
            if not pool:
                break
            form, kind = _form(rng.choice(pool), rng)
            sentences.append(_mention(form, kind, rng))
            if form not in marked:
                marked.append(form)
        if phone_rng.random() < PHONE_RATE:
            sentence, number = _phone(phone_rng)
            sentences.append(sentence)
            if number not in marked:
                marked.append(number)
        fields: dict = {}
        record_marks = {TEXT_PATH: marked}
        if field_rng.random() < FIELD_RATE:
            pool = off if off and (field_rng.random() < OFF_SHIFT or not on) else list(on.values())
            if pool:
                form, kind = _form(field_rng.choice(pool), field_rng)
                fields, named = _fields(form, field_rng)
                record_marks |= {p: [form] if p == named else [] for p in _paths(fields)}
        records.append({"source": source, "native_id": str(eid), "t_event": t, "t_recorded": known,
                        "fields": fields, "text": " ".join([payload["text"], *sentences]),
                        "author": author_name, "parts": [], "attachments": []})
        marks.append(record_marks)
    last = max([start] + [e[3] for e in entries])
    return records, marks, rota, (last - start) // DAY + 1


def write_raw(db: Path | str, out_dir: Path | str, people: Path | str, overlay: Optional[Path | str] = None,
              seed: Optional[int] = None) -> dict[str, Any]:
    """Write the raw records and the synthetic shift list under ``out_dir`` (see the module doc)."""
    records, marks, rota, days = raw_records(db, people, overlay, seed)
    out = Path(out_dir)
    path, shifts = out / RECORDS_FILE, out / SHIFTLIST_DIR
    for old in (path.parent, shifts):
        if old.exists():
            shutil.rmtree(old)
    path.parent.mkdir(parents=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    # Q20: the audit's JSONL format, keyed by (source, native_id), so audit.score runs unchanged.
    # One line per string of each record (the text, then every field string), keyed by its path.
    (out / MARKS_FILE).write_text("".join(
        json.dumps({"native_id": r["native_id"], "source": r["source"], "path": p, "marked": m,
                    "wrongly_replaced": []}, ensure_ascii=False) + "\n"
        for r, by_path in zip(records, marks) for p, m in by_path.items()), encoding="utf-8")
    n_shifts = rota.write(shifts, days)
    flat = [n for by_path in marks for m in by_path.values() for n in m]
    phones = sum(any(ch.isdigit() for ch in n) and "@" not in n for n in flat)
    return {"records": len(records), "records_path": str(path), "shiftlist": str(shifts),
            "marks": str(out / MARKS_FILE),
            "shifts": n_shifts, "names": len(flat) - phones, "phones": phones}
