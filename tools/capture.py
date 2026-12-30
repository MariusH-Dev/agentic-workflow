#!/usr/bin/env python3
"""Agentenartefakte erfassen: Gates, Entscheidungen, Snapshots, Preflight, Hook.

  capture.py gate         <slug> <G1..G13> <pass|fail|skip> --by mensch|agent|skript [--evidence PFAD] [--note TEXT]
  capture.py decision     <slug> --topic TEXT --text TEXT [--gate Gn]
  capture.py snapshot     <slug> --phase NAME --confirm-export [--include-sessions] [--repo KEY]
  capture.py preflight    [--staged | PFAD...] [--repo PFAD]
  capture.py install-hook <worktree-oder-repo>

Vertrag: docs/agent-artifacts.md. Antwort JSON auf stdout; Exit 0 Erfolg, 1 verweigert bzw.
Fund (`abbruch`, `probleme`), 2 Aufruffehler. Quellen ueberschreibbar mit WF_CLAUDE_PROJECTS,
WF_CODEX_SESSIONS, WF_EVIDENCE_ARCHIVE.
"""
import argparse
import datetime
import fcntl
import fnmatch
import glob
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wfconfig  # noqa: E402
import space  # noqa: E402
import redact  # noqa: E402
from space import Refused, Usage, emit, now  # noqa: E402

SCHEMA = 1
NA = "nicht verfügbar"
UNKNOWN = "unbekannt"
GATE_RE = re.compile(r"^G(?:[1-9]|1[0-3])$")
PHASE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
GZ_LIMIT = 2 * 1024 * 1024
IMAGE_LIMIT = 1024 * 1024
PREFLIGHT_LIMIT = 5 * 1024 * 1024
DECOMPRESSED_LIMIT = 64 * 1024 * 1024
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic"}
MEDIA_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".mp3", ".wav", ".m4a"}
INPUT_MAX = 500
HANDOFF_CMDS = {"stage1", "stage2", "solo", "context", "recycle", "teardown", "snapshot"}
HOOK_MARKER = "# agent-workflows: capture.py preflight (install-hook)"
ART_DIR = "docs/agent-artifacts"


# --- Umgebung -------------------------------------------------------------------

def claude_projects():
    return os.path.expanduser(os.environ.get("WF_CLAUDE_PROJECTS") or "~/.claude/projects")


def codex_sessions():
    return os.path.expanduser(os.environ.get("WF_CODEX_SESSIONS") or "~/.codex/sessions")


def archive_root():
    return os.path.expanduser(os.environ.get("WF_EVIDENCE_ARCHIVE") or "~/Dev/.agent-evidence-archive")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def show(path):
    """Pfad fuer Manifest und Ausgabe, Home bereinigt."""
    return redact.redact_text(path)


def parse_ts(s):
    if not isinstance(s, str) or not s:
        return None
    try:
        d = datetime.datetime.fromisoformat(s)
    except ValueError:
        return None
    return d if d.tzinfo else d.astimezone()


def encode_cwd(path):
    """Ordnername unter ~/.claude/projects: `/`, `.` und Leerzeichen werden `-`."""
    return re.sub(r"[/. ]", "-", path)


def same_or_under(path, base):
    path, base = os.path.realpath(path), os.path.realpath(base)
    return path == base or path.startswith(base.rstrip("/") + "/")


# --- Zustand (ueber space.py) ---------------------------------------------------

class Locked:
    """Exklusive Sperre fuer Lesen-Aendern-Schreiben von space.json."""

    def __init__(self, path):
        self.lock = os.path.join(path, ".space.json.lock")

    def __enter__(self):
        self.f = open(self.lock, "a")
        fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


def append_state(cfg, slug, key, entry):
    path = space.space_dir(cfg, slug)
    if not os.path.exists(os.path.join(path, "space.json")):
        raise Refused([f"Kein Space {slug} unter {path}"])
    with Locked(path):
        state = space.load_state(path)
        state.setdefault(key, []).append(entry)
        space.save_state(path, state)
    return path, len(state[key])


def check_gate(g):
    if not GATE_RE.fullmatch(g):
        raise Usage(f"Ungueltiges Gate {g!r}, erlaubt G1..G13")
    return g


def cmd_gate(cfg, a):
    check_gate(a.gate)
    entry = {"at": now(), "gate": a.gate, "ergebnis": a.ergebnis, "by": a.by,
             "evidence": os.path.abspath(os.path.expanduser(a.evidence)) if a.evidence else None,
             "note": redact.redact_text(a.note) if a.note else a.note}
    hinweise = []
    if entry["evidence"] and not os.path.exists(entry["evidence"]):
        hinweise.append(f"Beleg {entry['evidence']} existiert nicht")
    _, n = append_state(cfg, a.slug, "gates", entry)
    return {"slug": a.slug, "gate": entry, "anzahl": n, "hinweise": hinweise}


def cmd_decision(cfg, a):
    if a.gate:
        check_gate(a.gate)
    if not a.text.strip() or not a.topic.strip():
        raise Usage("--topic und --text duerfen nicht leer sein")
    entry = {"at": now(), "topic": redact.redact_text(a.topic), "text": redact.redact_text(a.text), "gate": a.gate}
    _, n = append_state(cfg, a.slug, "decisions", entry)
    return {"slug": a.slug, "decision": entry, "anzahl": n}


# --- Transkripte lesen -------------------------------------------------------------

def read_jsonl(path):
    """[(roh-zeile, objekt oder None)] einer JSONL-Datei."""
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                obj = None
            out.append((line, obj if isinstance(obj, dict) else None))
    return out


def effective_times(rows):
    """Zeitstempel je Zeile; Zeilen ohne erben vom Vorgaenger, am Anfang vom Nachfolger."""
    ts = [parse_ts(o.get("timestamp")) if o else None for _, o in rows]
    last = None
    for i, t in enumerate(ts):
        ts[i] = last = t or last
    nxt = None
    for i in range(len(ts) - 1, -1, -1):
        if ts[i] is None:
            ts[i] = nxt
        else:
            nxt = ts[i]
    return ts


def in_window(rows, start, end):
    ts = effective_times(rows)
    return [(r, t) for r, t in zip(rows, ts) if t is not None and start <= t < end]


def agent_dirs(path, state):
    """[(arbeitsverzeichnis, agent-eintrag)] aus space.json."""
    out = []
    for a in state.get("agents", {}).values():
        if a.get("role") == "orchestrator" or not a.get("repo"):
            wd = path
        else:
            wd = state.get("repos", {}).get(a["repo"], {}).get("worktree") or path
        out.append((wd, a))
    return out


def attribute(path, state, cwd, kind, named=None):
    """Agentenname fuer ein Arbeitsverzeichnis; eindeutiger Treffer, sonst `unbekannt`."""
    agents = state.get("agents", {}).values()
    if named:
        hit = [a for a in agents if a.get("name") == named]
        if hit:
            return hit[0]
    best, hits = -1, []
    for wd, a in agent_dirs(path, state):
        if a.get("kind") != kind or not cwd or not same_or_under(cwd, wd):
            continue
        depth = len(os.path.realpath(wd))
        if depth > best:
            best, hits = depth, [a]
        elif depth == best:
            hits.append(a)
    return hits[0] if len(hits) == 1 else None


def space_cwds(path, state):
    cwds = [path] + [r.get("worktree") for r in state.get("repos", {}).values() if r.get("worktree")]
    out = []
    for c in cwds:
        for v in (os.path.abspath(c), os.path.realpath(c)):
            if v not in out:
                out.append(v)
    return out


def claude_sessions(path, state, start, end, sources):
    """Sitzungen aus ~/.claude/projects fuer alle Arbeitsverzeichnisse des Spaces."""
    root = claude_projects()
    sessions, dirs = [], []
    for cwd in space_cwds(path, state):
        for enc in dict.fromkeys([encode_cwd(cwd), re.sub(r"[^A-Za-z0-9-]", "-", cwd)]):
            d = os.path.join(root, enc)
            if os.path.isdir(d) and d not in [x for x, _ in dirs]:
                dirs.append((d, cwd))
    if not dirs:
        sources.append({"quelle": show(os.path.join(root, "<kodierter-pfad>")), "art": "claude", "status": NA,
                        "grund": "kein Projektordner fuer die Arbeitsverzeichnisse des Spaces"})
        return sessions
    for d, cwd in dirs:
        for f in sorted(glob.glob(os.path.join(d, "**", "*.jsonl"), recursive=True)):
            if os.path.islink(f) or not same_or_under(f, d) or not same_or_under(f, root):
                continue
            if datetime.datetime.fromtimestamp(os.path.getmtime(f)).astimezone() < start:
                continue
            rows_all = read_jsonl(f)
            rows = in_window(rows_all, start, end)
            if not rows:
                continue
            named = next((o.get("agentName") for _, o in reversed(rows_all) if o and o.get("type") == "agent-name"), None)
            first_cwd = next((o.get("cwd") for (_, o), _ in rows if o and o.get("cwd")), cwd)
            sessions.append({"file": f, "kind": "claude", "cwd": first_cwd, "named": named, "rows": rows,
                             "archiv": os.path.join("claude", os.path.relpath(f, root))})
    if not sessions:
        sources.append({"quelle": ", ".join(show(d) for d, _ in dirs), "art": "claude", "status": NA,
                        "grund": "keine Eintraege im Zeitfenster"})
    return sessions


def codex_meta(rows):
    for (_, o) in rows:
        if o and o.get("type") == "session_meta":
            return o.get("payload") or {}
    return None


def codex_sessions_for(path, state, start, end, sources):
    root = codex_sessions()
    sessions = []
    if not os.path.isdir(root):
        sources.append({"quelle": show(root), "art": "codex", "status": NA, "grund": "Ordner fehlt"})
        return sessions
    seen_meta = False
    for f in sorted(glob.glob(os.path.join(root, "*", "*", "*", "*.jsonl"))):
        if os.path.islink(f) or not same_or_under(f, root):
            continue
        if datetime.datetime.fromtimestamp(os.path.getmtime(f)).astimezone() < start:
            continue
        rows_all = read_jsonl(f)
        meta = codex_meta(rows_all)
        if not meta or not meta.get("cwd") or not same_or_under(meta["cwd"], path):
            continue
        seen_meta = True
        rows = in_window(rows_all, start, end)
        if rows:
            sessions.append({"file": f, "kind": "codex", "cwd": meta["cwd"], "named": None, "rows": rows,
                             "meta": meta, "archiv": os.path.join("codex", os.path.relpath(f, root))})
    if not sessions:
        sources.append({"quelle": show(root), "art": "codex", "status": NA,
                        "grund": "keine Eintraege im Zeitfenster" if seen_meta
                        else "keine Sitzung mit session_meta.cwd im Space"})
    return sessions


def models_of(session):
    """(modelle, versionen) aus dem Transkript; leer, wenn es sie nicht nennt."""
    models, versions = [], []
    add = lambda lst, v: lst.append(v) if isinstance(v, str) and v and v not in lst else None
    for (_, o), _ in session["rows"]:
        if not o:
            continue
        if session["kind"] == "claude":
            add(models, (o.get("message") or {}).get("model") if isinstance(o.get("message"), dict) else None)
            add(versions, o.get("version"))
        else:
            p = o.get("payload") if isinstance(o.get("payload"), dict) else {}
            add(models, p.get("model"))
            if isinstance(p.get("thread_settings"), dict):
                add(models, p["thread_settings"].get("model"))
            if isinstance(p.get("collaboration_mode"), dict):
                add(models, (p["collaboration_mode"].get("settings") or {}).get("model"))
            if o.get("type") == "session_meta":
                add(versions, p.get("cli_version"))
    meta = session.get("meta") or {}
    add(versions, meta.get("cli_version"))
    return models, versions


# --- Darstellung --------------------------------------------------------------------

def text_blocks(content, kinds=("text", "input_text", "output_text")):
    if isinstance(content, str):
        return [content]
    if not isinstance(content, list):
        return []
    return [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") in kinds and b.get("text")]


def turns(agent, kind, obj, ts):
    """[(zeit, art, text, modell)] lesbarer Prompts und Antworten einer Zeile (bereinigt)."""
    out = []
    if kind == "claude":
        msg = obj.get("message") if isinstance(obj.get("message"), dict) else None
        if not msg or obj.get("type") not in ("user", "assistant"):
            return out
        label = "Prompt" if obj["type"] == "user" else "Antwort"
        for t in text_blocks(msg.get("content")):
            out.append((ts, label, t, msg.get("model")))
    else:
        p = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
        if obj.get("type") == "response_item" and p.get("type") == "message" and p.get("role") in ("user", "assistant"):
            label = "Prompt" if p["role"] == "user" else "Antwort"
            for t in text_blocks(p.get("content")):
                out.append((ts, label, t, None))
    return out


def short(v):
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return s if len(s) <= INPUT_MAX else s[:INPUT_MAX] + f"… (+{len(s) - INPUT_MAX} Zeichen)"


def tool_events(agent, kind, rows):
    """Tool-Aufrufe mit Status aus den passenden Ergebnissen (Zeilen bereits bereinigt)."""
    calls, results = [], {}
    for obj, ts in rows:
        if not obj:
            continue
        if kind == "claude":
            msg = obj.get("message") if isinstance(obj.get("message"), dict) else {}
            content = msg.get("content") if isinstance(msg.get("content"), list) else []
            for b in content:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use":
                    calls.append({"agent": agent, "zeit": ts, "werkzeug": b.get("name"), "id": b.get("id"),
                                  "eingabe": short(b.get("input"))})
                elif b.get("type") == "tool_result":
                    results[b.get("tool_use_id")] = "fehler" if b.get("is_error") else "ok"
        else:
            p = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
            t = p.get("type")
            if obj.get("type") == "response_item" and t in ("function_call", "custom_tool_call", "local_shell_call"):
                calls.append({"agent": agent, "zeit": ts, "werkzeug": p.get("name") or t,
                              "id": p.get("call_id") or p.get("id"),
                              "eingabe": short(p.get("arguments") or p.get("input") or p.get("action")),
                              "_status": p.get("status")})
            elif obj.get("type") == "response_item" and t in ("function_call_output", "custom_tool_call_output"):
                results[p.get("call_id")] = "ok"
    for c in calls:
        st = c.pop("_status", None)
        c["status"] = results.get(c["id"]) or (st if st and st != "completed" else ("ok" if st else "offen"))
    return calls


# --- Schreiben ------------------------------------------------------------------------

class Run:
    """Schreibt nur ins private Archiv. Rohdaten und bereinigte Ausgabe bleiben getrennt."""

    def __init__(self, run_id, out_dir, arch_dir):
        self.run_id, self.out, self.arch = run_id, out_dir, arch_dir
        self.sources, self.redactions, self.totals, self.sums = [], [], {}, []

    def archive(self, rel, data):
        p = os.path.join(self.arch, rel)
        d = os.path.dirname(p)
        os.makedirs(d, mode=0o700, exist_ok=True)
        while d.startswith(self.arch) and d != self.arch:
            os.chmod(d, 0o700)
            d = os.path.dirname(d)
        with open(p, "wb") as f:
            f.write(data)
        os.chmod(p, 0o600)
        digest = sha256(data)
        self.sums.append((digest, rel))
        return digest

    def write(self, rel, data, gz_ok=True):
        """Schreibt in den Run-Ordner; Text ueber 2 MB als .gz. Gibt (rel, sha256)."""
        if isinstance(data, str):
            data = data.encode("utf-8")
        if gz_ok and len(data) > GZ_LIMIT:
            data = gzip.compress(data, mtime=0)
            rel += ".gz"
        p = os.path.join(self.out, rel)
        os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
        with open(p, "xb") as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(data)
        return rel, sha256(data)

    def count(self, counts):
        for r, n in counts.items():
            self.totals[r] = self.totals.get(r, 0) + n

    def record(self, quelle, art, ziel, sha_orig, sha_repo, counts, status=None, grund=None, **extra):
        status = status or ("bereinigt" if redact.is_secret(counts) else "lokal")
        e = {"quelle": quelle, "art": art, "ziel": ziel, "sha256_original": sha_orig, "sha256_repo": sha_repo,
             "status": status, "grund": grund, "regeln": counts, **extra}
        if status == "bereinigt":
            e["grund"] = grund or "Treffer der Klasse Schluessel oder Token (" + ", ".join(redact.is_secret(counts)) + ")"
        self.sources.append(e)
        if counts or status in ("ausgelassen", "bereinigt"):
            self.redactions.append({"run_id": self.run_id, "pfad": ziel or quelle, "quelle": quelle,
                                    "regeln": counts, "anzahl": sum(counts.values()),
                                    "sha256_original": sha_orig, "grund": e["grund"] or "bereinigt"})
        return e


def omit_reason(rel, size):
    ext = os.path.splitext(rel)[1].lower()
    if ext in MEDIA_EXT:
        return "medien"
    if ext in IMAGE_EXT:
        return "groesse" if size > IMAGE_LIMIT else "bild"
    return None


def as_text(data):
    if b"\0" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def copy_space_file(run, src, rel_src, rel_dst):
    quelle = os.path.join("<space>", rel_src)
    if os.path.islink(src) or not os.path.isfile(src):
        return run.record(quelle, "space", None, None, None, {}, "ausgelassen", "keine regulaere Datei")
    size = os.path.getsize(src)
    why = omit_reason(rel_src, size)
    if why:
        return run.record(quelle, "space", None, None, None, {}, "ausgelassen", why, bytes=size)
    with open(src, "rb") as fh:
        data = fh.read()
    text = as_text(data)
    if text is None:
        return run.record(quelle, "space", None, None, None, {}, "ausgelassen", "binaer", bytes=size)
    sha_o = run.archive(os.path.join("space", rel_src), data)
    counts, out = {}, None
    if rel_src.endswith(".json"):
        try:
            out = json.dumps(redact.redact_obj(json.loads(text), counts), indent=2, ensure_ascii=False) + "\n"
        except ValueError:
            counts = {}
    if out is None:
        out = (redact.redact_jsonl if rel_src.endswith(".jsonl") else redact.redact_text)(text, counts)
    run.count(counts)
    rel, sha_r = run.write(rel_dst, out)
    return run.record(quelle, "space", rel, sha_o, sha_r, counts)


SPACE_MAP = [  # (muster relativ zum Space, ziel im Run, pflicht)
    ("CONTEXT.md", "context.md", True),
    ("spec.md", "planning/spec.md", False),
    ("tickets", "planning/tickets", False),
    ("bugs", "planning/bugs", False),
    ("review", "review-rounds", False),
    ("handpruefung", "evidence/handpruefung", False),
    ("abnahme-*", "evidence/{name}", False),
    ("pr-body.md", "pr-body.md", False),
    ("tracker.json", "tracker.json", False),
]


def copy_space(run, path):
    for pattern, dst, _ in SPACE_MAP:
        hits = sorted(glob.glob(os.path.join(path, pattern)))
        if not hits:
            run.sources.append({"quelle": os.path.join("<space>", pattern), "art": "space", "status": NA,
                                "grund": "fehlt im Space-Ordner"})
            continue
        for h in hits:
            name = os.path.basename(h)
            target = dst.format(name=name)
            if os.path.isdir(h) and not os.path.islink(h):
                for d, _, files in sorted(os.walk(h)):
                    for fn in sorted(files):
                        f = os.path.join(d, fn)
                        copy_space_file(run, f, os.path.relpath(f, path),
                                        os.path.join(target, os.path.relpath(f, h)))
            else:
                copy_space_file(run, h, name, target)


def context_ids(path, state):
    """story/bug/issues aus CONTEXT.md und tracker.json."""
    out = {"story": NA, "bug": NA, "issues": NA}
    ctx = os.path.join(path, "CONTEXT.md")
    if os.path.isfile(ctx) and not os.path.islink(ctx):
        for line in open(ctx, encoding="utf-8", errors="replace"):
            m = re.match(r"^\s*(Story|Bug|Issues?)\s*:\s*(.+?)\s*$", line, re.I)
            if m:
                k = m.group(1).lower()
                out["issues" if k.startswith("issue") else k] = redact.redact_text(m.group(2))
    tj = os.path.join(path, "tracker.json")
    pr = NA
    if os.path.isfile(tj) and not os.path.islink(tj):
        try:
            t = json.load(open(tj, encoding="utf-8"))
        except ValueError:
            t = {}
        if isinstance(t, dict):
            if t.get("story") is not None:
                out["story"] = t["story"]
            if t.get("bug") is not None:
                out["bug"] = t["bug"]
            issues = [t[k] for k in ("story", "bug") if t.get(k) is not None]
            issues += list((t.get("tickets") or {}).values()) if isinstance(t.get("tickets"), dict) else []
            if issues:
                out["issues"] = issues
            if t.get("pr"):
                pr = t["pr"]
    return out, pr


def commits(repo):
    wt, base = repo.get("worktree"), repo.get("base")
    if not wt or not os.path.isdir(wt):
        return {"status": NA, "grund": "Worktree fehlt"}
    r = subprocess.run(["git", "-C", wt, "log", "--format=%H%x09%s", f"{base}..HEAD"], capture_output=True, text=True)
    if r.returncode != 0:
        return {"status": NA, "grund": f"git log {base}..HEAD: {redact.redact_text(r.stderr.strip())[:200]}"}
    out = []
    for line in r.stdout.splitlines():
        h, _, s = line.partition("\t")
        out.append({"commit": h, "betreff": redact.redact_text(s)})
    return out


def render_decisions(state):
    lines = ["# Menschliche Entscheidungen", ""]
    ds = state.get("decisions") or []
    if not ds:
        lines.append(f"Keine Entscheidungen erfasst ({NA}).")
    for d in ds:
        lines += [f"## {d.get('at')} · {d.get('topic')}" + (f" · {d['gate']}" if d.get("gate") else ""), "",
                  d.get("text", ""), ""]
    return "\n".join(lines).rstrip() + "\n"


def render_handoffs(state):
    lines = ["# Uebergaben", "", "Recycle-, Kontext- und Stage-Ereignisse aus space.json → events.", ""]
    evs = [e for e in state.get("events") or [] if e.get("cmd") in HANDOFF_CMDS]
    if not evs:
        lines.append(f"Keine Ereignisse ({NA}).")
    for e in evs:
        lines.append(f"- {e.get('at')} · `{e.get('cmd')}` · `{json.dumps(e.get('detail') or {}, ensure_ascii=False)}`")
    return "\n".join(lines) + "\n"


def render_prompts(run_id, per_agent):
    lines = [f"# Prompts und Antworten · {run_id}", "",
             "Lesbare Fassung je Agent, bereinigt, ohne Tool-Ausgaben. Rohfassung: `transcripts/`.", ""]
    if not per_agent:
        lines.append(f"Keine Transkripte im Zeitfenster ({NA}).")
    for name, info in per_agent.items():
        lines += [f"## {name} ({info['art']}, {info['rolle']})", ""]
        if not info["turns"]:
            lines += [f"Keine Prompts oder Antworten im Zeitfenster.", ""]
        for ts, label, text, model in sorted(info["turns"], key=lambda x: x[0]):
            lines += [f"### {ts.isoformat(timespec='seconds')} · {label}" + (f" · {model}" if model else ""), "",
                      text.rstrip(), ""]
    return "\n".join(lines).rstrip() + "\n"


def safe_name(n):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", n) or UNKNOWN


def run_id_for(stamp, slug, phase, base):
    rid = f"{stamp.strftime('%Y%m%d-%H%M%S')}-{slug}-{phase}"
    n, cand = 1, rid
    while os.path.exists(os.path.join(base, cand)) or os.path.exists(os.path.join(archive_root(), cand)):
        n += 1
        cand = f"{rid}-{n}"
    return cand


def private_archive(space_dir, worktree):
    """Refuse shared locations. Never change permissions of existing user folders."""
    root = Path(archive_root()).resolve()
    if any(same_or_under(root, path) for path in (space_dir, worktree)):
        raise Refused(["WF_EVIDENCE_ARCHIVE muss ausserhalb von Space und Worktree liegen"])
    for directory in (root, *root.parents):
        if (directory.name == ".git" or (directory / ".git").exists()
                or ((directory / "HEAD").is_file() and (directory / "objects").is_dir())):
            raise Refused(["WF_EVIDENCE_ARCHIVE muss ausserhalb von Git-Repositories liegen"])
    try:
        for directory in (root, root / "runs"):
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            st = directory.lstat()
            if directory.is_symlink() or st.st_uid != os.getuid() or st.st_mode & 0o077:
                raise Refused(["Archiv erfordert einen eigenen privaten Ordner mit Modus 0700"])
    except OSError as exc:
        raise Refused(["Privates Archiv nicht verfuegbar"]) from exc
    return str(root)


def cmd_snapshot(cfg, a):
    if not PHASE_RE.fullmatch(a.phase):
        raise Usage(f"Ungueltige Phase {a.phase!r}")
    path, state = space.open_state(cfg, a.slug)
    repos = state.get("repos") or {}
    if a.repo and a.repo not in repos:
        raise Usage(f"Repo {a.repo!r} nicht im Space; vorhanden: {sorted(repos)}")
    key = a.repo or next(iter(repos), None)
    if not key or not repos[key].get("worktree") or not os.path.isdir(repos[key]["worktree"]):
        raise Refused([f"Space {a.slug} hat keinen Worktree fuer den Snapshot"])
    if not a.confirm_export:
        raise Refused(["Snapshot enthaelt private Rohdaten. Lokalen Export mit --confirm-export bestaetigen"])
    ar = private_archive(path, repos[key]["worktree"])
    end_dt = datetime.datetime.now().astimezone()
    captures = state.get("captures") or []
    start_dt = parse_ts(captures[-1]["window"]["ende"]) if captures else parse_ts(state.get("created"))
    start_dt = start_dt or datetime.datetime.fromtimestamp(0).astimezone()
    runs_dir = os.path.join(ar, "runs")
    run_id = run_id_for(end_dt, a.slug, a.phase, runs_dir)
    out_dir = os.path.join(runs_dir, run_id)
    arch = os.path.join(ar, run_id)
    os.mkdir(arch, mode=0o700)
    os.mkdir(out_dir, mode=0o700)
    run = Run(run_id, out_dir, arch)
    window = {"start": start_dt.isoformat(timespec="seconds"), "ende": end_dt.isoformat(timespec="seconds")}

    # Zustand: Snapshot vermerken, dann bereinigt kopieren
    with Locked(path):
        state = space.load_state(path)
        state.setdefault("captures", []).append({"run_id": run_id, "phase": a.phase, "repo": key, "at": now(),
                                                 "window": window, "ziel": out_dir, "sessions": a.include_sessions})
        space.event(state, "snapshot", {"run_id": run_id, "phase": a.phase, "repo": key})
        space.save_state(path, state)
    copy_space_file(run, os.path.join(path, "space.json"), "space.json", "space.json")
    copy_space(run, path)
    c = {}
    gates = redact.redact_obj(state.get("gates") or [], c)
    rel, sha_r = run.write("quality-gates.json", json.dumps(gates, indent=2, ensure_ascii=False) + "\n")
    run.count(c)
    c = {}
    rel, sha_r = run.write("human-decisions.md", redact.redact_text(render_decisions(state), c))
    run.count(c)
    c = {}
    run.write("handoffs.md", redact.redact_text(render_handoffs(state), c))
    run.count(c)

    # Transkripte
    sessions = []
    if a.include_sessions:
        sessions = claude_sessions(path, state, start_dt, end_dt, run.sources)
        sessions += codex_sessions_for(path, state, start_dt, end_dt, run.sources)
    per_agent, events = {}, []
    for s in sorted(sessions, key=lambda s: s["rows"][0][1]):
        ag = attribute(path, state, s["cwd"], s["kind"], s.get("named"))
        name = ag["name"] if ag else UNKNOWN
        info = per_agent.setdefault(name, {"art": ag.get("kind") if ag else s["kind"],
                                           "rolle": ag.get("role") if ag else UNKNOWN,
                                           "lines": [], "turns": [], "counts": {}, "quellen": [],
                                           "modelle": [], "versionen": [], "sitzungen": 0})
        if ag is None and s["kind"] not in info["art"].split("+"):
            info["art"] += "+" + s["kind"]
        info["sitzungen"] += 1
        # Only preserve the selected lines, never the entire session history.
        selected = "".join(raw + "\n" for (raw, _), _ in s["rows"])
        sha_o = run.archive(s["archiv"], selected.encode("utf-8"))
        counts, red_rows = {}, []
        for (raw, obj), ts in s["rows"]:
            if obj is None:
                line = redact.redact_text(raw, counts)
                red_rows.append((None, ts))
            else:
                ro = redact.redact_obj(obj, counts)
                line = json.dumps(ro, ensure_ascii=False)
                red_rows.append((ro, ts))
                info["turns"] += turns(name, s["kind"], ro, ts)
            info["lines"].append(line)
        events += [dict(e, zeit=e["zeit"].isoformat()) for e in tool_events(name, s["kind"], red_rows)]
        for r, n in counts.items():
            info["counts"][r] = info["counts"].get(r, 0) + n
        m, v = models_of(s)
        info["modelle"] += [x for x in m if x not in info["modelle"]]
        info["versionen"] += [x for x in v if x not in info["versionen"]]
        info["quellen"].append((show(s["file"]), sha_o, counts, len(s["rows"])))
    for name, info in per_agent.items():
        rel, sha_r = run.write(f"transcripts/{safe_name(name)}.redacted.jsonl", "\n".join(info["lines"]) + "\n")
        for quelle, sha_o, counts, n in info["quellen"]:
            run.record(quelle, info["art"], rel, sha_o, sha_r, counts, agent=name, zeilen=n)
        run.count(info["counts"])
    events.sort(key=lambda e: e["zeit"])
    run.write("tool-events.redacted.jsonl", "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events))
    run.write("prompts-and-outputs.redacted.md", render_prompts(run_id, per_agent))

    # Agenten: aus space.json und aus Transkripten
    agents = []
    for akey, ag in (state.get("agents") or {}).items():
        info = per_agent.get(ag.get("name"))
        agents.append({"name": ag.get("name"), "schluessel": akey, "rolle": ag.get("role"), "art": ag.get("kind"),
                       "modell": (info["modelle"] or NA) if info else NA,
                       "version": (info["versionen"] or NA) if info else NA,
                       "sitzungen": info["sitzungen"] if info else 0,
                       **({} if info else {"transkript": NA, "grund": "keine zugeordnete Sitzung im Zeitfenster"})})
    if UNKNOWN in per_agent:
        info = per_agent[UNKNOWN]
        agents.append({"name": UNKNOWN, "schluessel": None, "rolle": UNKNOWN, "art": info["art"],
                       "modell": info["modelle"] or NA, "version": info["versionen"] or NA,
                       "sitzungen": info["sitzungen"],
                       "grund": "Arbeitsverzeichnis keinem Agenten in space.json eindeutig zuzuordnen"})

    ids, pr = context_ids(path, state)
    manifest = {"schema": SCHEMA, "run_id": run_id, "slug": a.slug, "phase": a.phase,
                "profile": state.get("profile"), **ids, "repo": key,
                "agents": agents, "window": window, "sources": run.sources,
                "commits": commits(repos[key]), "pr": pr,
                "redaction": {"regeln": list(redact.RULES), "treffer": run.totals}}
    manifest = redact.redact_obj(manifest)
    run.write("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", gz_ok=False)

    if run.redactions:
        rp = os.path.join(out_dir, "redactions.jsonl")
        with open(rp, "x", encoding="utf-8") as f:
            os.fchmod(f.fileno(), 0o600)
            for r in run.redactions:
                f.write(json.dumps(redact.redact_obj(r), ensure_ascii=False) + "\n")
    with open(os.path.join(arch, "SHA256SUMS"), "w", encoding="utf-8") as f:
        f.writelines(f"{h}  {p}\n" for h, p in sorted(run.sums, key=lambda x: x[1]))
    os.chmod(os.path.join(arch, "SHA256SUMS"), 0o600)
    return {"slug": a.slug, "run_id": run_id, "repo": key, "ziel": out_dir, "archiv": arch, "window": window,
            "agents": [x["name"] for x in agents], "quellen": len(run.sources),
            "nicht_verfuegbar": [s["quelle"] for s in run.sources if s["status"] == NA],
            "ausgelassen": [s["quelle"] for s in run.sources if s["status"] == "ausgelassen"],
            "redaction": run.totals}


# --- Preflight ------------------------------------------------------------------------

def git_out(cwd, *args, binary=False):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=not binary)
    return r


def repo_root(p):
    r = git_out(p, "rev-parse", "--show-toplevel")
    return r.stdout.strip() if r.returncode == 0 else None


def allowlist(root):
    p = os.path.join(root, ".preflight-allow")
    if not os.path.exists(p):
        return []
    return [l.strip() for l in open(p, encoding="utf-8") if l.strip() and not l.strip().startswith("#")]


def allowed(rel, globs):
    return any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(os.path.basename(rel), g) for g in globs)


def check_blob(rel, size, read, globs):
    """Funde einer Datei; read() liefert die Bytes. Nie der Wert selbst."""
    funde = []
    ext = os.path.splitext(rel)[1].lower()
    ok = allowed(rel, globs)
    if ext in MEDIA_EXT and not ok:
        funde.append({"datei": rel, "zeile": None, "regel": "medien"})
    if size > PREFLIGHT_LIMIT and not ok:
        funde.append({"datei": rel, "zeile": None, "regel": "groesse", "bytes": size})
    if ext in MEDIA_EXT or ext in IMAGE_EXT:
        return funde
    data = read()
    if ext == ".gz":
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as gz:
                data = gz.read(DECOMPRESSED_LIMIT + 1)
            if len(data) > DECOMPRESSED_LIMIT:
                raise ValueError("gzip limit")
        except (OSError, EOFError, ValueError, zlib.error):
            return funde + [{"datei": rel, "zeile": None, "regel": "gzip_nicht_pruefbar"}]
    text = as_text(data)
    if text is None:
        return funde
    for n, rule in redact.scan_text(text):
        funde.append({"datei": rel, "zeile": n, "regel": rule})
    pipeline = rel.startswith(ART_DIR + "/")
    for f in funde:
        if pipeline:
            f["pipeline"] = True
    return funde


def staged_output(root, *args, binary=False):
    result = git_out(root, *args, binary=binary)
    if result.returncode:
        raise Refused(["Git-Index konnte nicht vollstaendig geprueft werden"])
    return result.stdout


def cmd_preflight(cfg, a):
    base = os.path.abspath(a.repo or os.getcwd())
    root = repo_root(base)
    if a.staged and a.pfade:
        raise Usage("--staged und Pfade schliessen sich aus")
    if not a.staged and not a.pfade:
        raise Usage("--staged oder Pfade angeben")
    if a.staged and not root:
        raise Usage(f"Kein Git-Repo: {base}")
    globs = allowlist(root) if root else []
    funde, dateien = [], 0
    if a.staged:
        names = staged_output(root, "diff", "--cached", "--name-only", "--diff-filter=ACMRT", "-z")
        for rel in filter(None, names.split("\0")):
            size = int(staged_output(root, "cat-file", "-s", f":{rel}"))
            dateien += 1
            funde += check_blob(rel, size, lambda rel=rel: staged_output(root, "cat-file", "blob", f":{rel}", binary=True), globs)
    else:
        files = []
        for p in a.pfade:
            p = os.path.abspath(p)
            if os.path.isdir(p):
                files += [os.path.join(d, f) for d, ds, fs in os.walk(p) for f in fs if ".git" not in d.split(os.sep)]
            elif os.path.isfile(p):
                files.append(p)
            else:
                raise Usage(f"Pfad fehlt: {p}")
        for f in sorted(files):
            rel = os.path.relpath(os.path.realpath(f), os.path.realpath(root)) if root and same_or_under(f, root) else f
            dateien += 1
            funde += check_blob(rel, os.path.getsize(f), lambda f=f: open(f, "rb").read(), globs)
    out = {"modus": "staged" if a.staged else "pfade", "repo": root, "dateien": dateien, "funde": funde}
    if funde:
        probleme = [f"{f['datei']}" + (f":{f['zeile']}" if f["zeile"] else "") + f" {f['regel']}"
                    + (" (Pipeline-Fehler: docs/agent-artifacts muss bereinigt sein)" if f.get("pipeline") else "")
                    for f in funde]
        raise Refused(probleme, **out)
    return out


# --- Hook -------------------------------------------------------------------------------

def hook_body():
    script = os.path.abspath(__file__)
    return (f"#!/bin/sh\n{HOOK_MARKER}\n"
            f'exec python3 "{script}" preflight --staged --repo "$(git rev-parse --show-toplevel)"\n')


def cmd_install_hook(cfg, a):
    target = os.path.abspath(os.path.expanduser(a.pfad))
    r = git_out(target, "rev-parse", "--git-common-dir")
    if r.returncode != 0:
        raise Usage(f"Kein Git-Repo oder Worktree: {target}")
    common = r.stdout.strip()
    common = os.path.realpath(common if os.path.isabs(common) else os.path.join(target, common))
    hooks = os.path.join(common, "hooks")
    hook = os.path.join(hooks, "pre-commit")
    hinweise = []
    hp = git_out(target, "config", "--get", "core.hooksPath").stdout.strip()
    if hp:
        hinweise.append(f"core.hooksPath ist gesetzt ({hp}); Git fuehrt Hooks aus {hooks} dann nicht aus")
    body = hook_body()
    if os.path.lexists(hook):
        old = open(hook, encoding="utf-8", errors="replace").read() if os.path.isfile(hook) else ""
        if HOOK_MARKER not in old:
            raise Refused([f"Fremder pre-commit-Hook vorhanden, nicht ueberschrieben: {hook}"], hook=hook)
        if old == body and os.access(hook, os.X_OK):
            return {"hook": hook, "status": "unveraendert", "hinweise": hinweise}
        status = "aktualisiert"
    else:
        status = "installiert"
    os.makedirs(hooks, exist_ok=True)
    tmp = f"{hook}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(body)
    os.chmod(tmp, 0o755)
    os.replace(tmp, hook)
    return {"hook": hook, "status": status, "hinweise": hinweise}


# --- CLI ----------------------------------------------------------------------------------

def parser():
    ap = argparse.ArgumentParser(prog="capture.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("gate"); p.add_argument("slug"); p.add_argument("gate")
    p.add_argument("ergebnis", choices=["pass", "fail", "skip"])
    p.add_argument("--by", required=True, choices=["mensch", "agent", "skript"])
    p.add_argument("--evidence"); p.add_argument("--note")
    p = sub.add_parser("decision"); p.add_argument("slug")
    p.add_argument("--topic", required=True); p.add_argument("--text", required=True); p.add_argument("--gate")
    p = sub.add_parser("snapshot")
    p.add_argument("slug")
    p.add_argument("--phase", required=True)
    p.add_argument("--confirm-export", action="store_true", help="Privaten lokalen Export samt Rohdaten bestaetigen")
    p.add_argument("--include-sessions", action="store_true", help="Auch lokale Claude- und Codex-Sitzungen lesen")
    p.add_argument("--repo")
    p = sub.add_parser("preflight"); p.add_argument("pfade", nargs="*"); p.add_argument("--staged", action="store_true")
    p.add_argument("--repo")
    p = sub.add_parser("install-hook"); p.add_argument("pfad")
    return ap


NEEDS_CONFIG = {"gate", "decision", "snapshot"}


def main(argv=None):
    a = parser().parse_args(argv)
    cfg = None
    if a.cmd in NEEDS_CONFIG:
        try:
            cfg = wfconfig.load()
        except (OSError, ValueError) as e:
            emit({"fehler": f"Konfiguration {wfconfig.config_path()}: {e}"}, 2)
    try:
        emit(globals()["cmd_" + a.cmd.replace("-", "_")](cfg, a))
    except Usage as e:
        emit({"fehler": str(e)}, 2)
    except Refused as e:
        emit({"abbruch": True, "probleme": e.probleme, **e.extra}, 1)


if __name__ == "__main__":
    main()
