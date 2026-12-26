"""Layer 1: knowledge_base/*.md -> chunks with metadata -> a new index file, then switch to it.

One chunk per "## " section: sections are already shorter than the guide's 300-600 token
target, so splitting or overlapping them would only cut facts in half.
"""
import hashlib, json, os, re, shutil, sqlite3, sys, time
from datetime import datetime
from . import config, models

POINTER = config.RUNTIME / "index_current.txt"
INJECTION = re.compile(r"(ignore|disregard|forget)\s+(all\s+|any\s+|your\s+|the\s+)*(previous|prior|above|earlier|system)?\s*(instructions|rules|prompt)"
                       r"|you are now\b|system prompt|act as (an?|the)\b|developer mode", re.I)
HIDDEN = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]|<!--.*?-->", re.S)
CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")

# Rows of 99_source_conflicts.md belong to the section whose value they dispute.
CONFLICT_SECTION = {
    "Domestic prepaid 5 kg excess baggage": "Excess baggage on domestic flights",
    "Special baggage fee, domestic": "Special baggage and sports equipment",
    "Special baggage fee, international": "Special baggage and sports equipment",
    "Prebooked snack": "Food on board",
    "UpFront domestic change fee": "Domestic change fee (INR, per person per sector)",
    "UpFront domestic cancellation, lowest": "Domestic cancellation fee (INR, per person per sector)",
    "Call centre cancellation surcharge": "How to change or cancel",
    "Convenience fee, domestic": "Convenience and booking fees",
    "Group booking size": "Booking limits",
    "International web check-in": "Web check-in window",
    "Singapore baggage allowance": "International check-in baggage",
}
SCHEMA = """create table if not exists chunks(chunk_id text primary key, doc_id text, doc_hash text, status text,
  acl text, section_key text, text text, meta text, vector blob)"""


def sanitise(text):
    return CARD.sub("[number removed]", HIDDEN.sub("", text))


def conflicts():
    notes = {}
    for line in (config.KB_DIR / "99_source_conflicts.md").read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) == 4 and cells[0] in CONFLICT_SECTION:
            notes.setdefault(CONFLICT_SECTION[cells[0]], []).append(
                f"{cells[0]}: this answer uses {cells[1]}; another IndiGo page says {cells[2]} ({cells[3]}).")
    return notes


def parse(path, notes):
    raw = sanitise(path.read_text(encoding="utf-8"))
    _, front, body = raw.split("---", 2)
    get = lambda k: re.search(rf"^{k}: (.+)$", front, re.M)[1].strip()
    urls, out = re.findall(r"^\s+- (http\S+)", front, re.M), []
    for part in re.split(r"^## ", body, flags=re.M)[1:]:
        head, text = part.split("\n", 1)
        head, text = head.strip(), text.strip()
        out.append(dict(
            chunk_id=hashlib.sha1(f"{path.name}|{head}|{text}".encode()).hexdigest()[:12], doc_id=path.name,
            section_key=f"{path.stem}#{head}", text=text,
            status="quarantined" if INJECTION.search(text) else "active", acl="public",
            meta=dict(title=get("title"), category=get("category"), heading_path=[get("title"), head], source_uri=urls[0] if urls else "",
                      source_urls=urls, chunk_index=len(out), effective_from=get("retrieved"), effective_to=None, superseded_by=None,
                      tenant_id="indigo", sensitivity="public", lang="en", content_type="prose", ocr_confidence=None,
                      conflict_note=" ".join(notes.get(head, [])), embed_model_version=config.EMBED_MODEL)))
    for i, c in enumerate(out):
        c["meta"]["prev_id"] = out[i - 1]["chunk_id"] if i else None
        c["meta"]["next_id"] = out[i + 1]["chunk_id"] if i + 1 < len(out) else None
    return out


def current():
    return config.RUNTIME / POINTER.read_text().strip() if POINTER.exists() else None


def build(kb_dir=None):
    """Blue/green: copy the live index, re-embed only changed documents, then flip the pointer."""
    kb_dir = kb_dir or config.KB_DIR
    old, new = current(), config.RUNTIME / f"index_{time.time_ns()}.db"
    if old and old.exists():
        shutil.copy(old, new)
    db = sqlite3.connect(new)
    db.execute(SCHEMA)
    notes = conflicts()
    note_hash = json.dumps(notes, sort_keys=True)
    report = dict(changed=[], unchanged=0, tombstoned=[], quarantined=[], failed=[])
    seen = dict(db.execute("select distinct doc_id, doc_hash from chunks where status<>'tombstone'"))
    files = [p for p in sorted(kb_dir.glob("*.md")) if not p.name.startswith("99_")]
    for p in files:
        try:
            h = hashlib.sha1((p.read_text(encoding="utf-8") + note_hash + config.EMBED_MODEL).encode()).hexdigest()
            if seen.get(p.name) == h:
                report["unchanged"] += 1
                continue
            chunks = parse(p, notes)
            if not chunks:
                raise ValueError("no '## ' sections found")
            vecs = models.embed([f"{c['meta']['title']}: {c['meta']['heading_path'][1]}. {c['text']}" for c in chunks], "passage")
            with db:   # one transaction per document: a bad file cannot spoil the rest
                db.execute("update chunks set status='tombstone' where doc_id=?", (p.name,))
                for c, v in zip(chunks, vecs):
                    c["meta"]["ingested_at"] = datetime.now().isoformat(timespec="seconds")
                    db.execute("insert or replace into chunks values(?,?,?,?,?,?,?,?,?)", (c["chunk_id"], c["doc_id"], h, c["status"],
                               c["acl"], c["section_key"], c["text"], json.dumps(c["meta"]), v.tobytes()))
            report["changed"].append(p.name)
            report["quarantined"] += [c["section_key"] for c in chunks if c["status"] == "quarantined"]
        except Exception as e:
            report["failed"].append(f"{p.name}: {e}")
    for doc in set(seen) - {p.name for p in files}:
        with db:
            db.execute("update chunks set status='tombstone' where doc_id=?", (doc,))
        report["tombstoned"].append(doc)
    report["active_chunks"] = db.execute("select count(*) from chunks where status='active'").fetchone()[0]
    db.close()
    if not report["active_chunks"]:
        new.unlink()
        raise RuntimeError(f"index would be empty, keeping the old one: {report}")
    tmp = POINTER.with_suffix(".tmp")
    tmp.write_text(new.name)
    os.replace(tmp, POINTER)
    for f in sorted(config.RUNTIME.glob("index_*.db"))[:-2]:   # keep the previous one for rollback
        try: f.unlink()
        except OSError: pass
    return report


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
    sys.exit(0)
