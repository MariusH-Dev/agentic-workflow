#!/usr/bin/env python3
"""Bereinigung von Agentenartefakten: Geheimnisse, E-Mail-Adressen, Home-Pfade.

  redact.py apply PFAD --out PFAD [--jsonl]     bereinigt eine Datei, Zaehlung als JSON
  redact.py scan  PFAD...                       Funde (Datei, Zeile, Regel), nie der Wert

Vertrag: docs/agent-artifacts.md. Ersetzt durch <REDACTED:regel>, Home-Pfade durch ~.
Exit 0 Erfolg (scan: keine Funde), 1 Funde, 2 Aufruffehler.
"""
import argparse, json, os, re, sys

PLACEHOLDER = "<REDACTED:{}>"

# Klasse Schluessel oder Token; ein Treffer macht eine Datei im Manifest zu `bereinigt`.
SECRET_RULES = ("privater_schluessel", "anthropic_key", "openai_key", "github", "aws_key", "jwt",
                "authorization", "verbindung", "zuweisung")
RULES = SECRET_RULES + ("sitzung", "email", "home_pfad")

SECRET_NAME = (r"[\w.-]*(?:password|passwd|passphrase|secret|secret[_-]?key|token|api[_-]?key|apikey|"
               r"access[_-]?key|private[_-]?key)")
SECRET_KEY_RE = re.compile(rf"^{SECRET_NAME}$", re.I)
AUTH_KEY_RE = re.compile(r"^(?:proxy-)?authorization$", re.I)
SKIP_VALUES = {"", "null", "none", "true", "false", "undefined", "nil"}

_PEM = r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"
PATTERNS = [  # (regel, muster, ersetzung oder None = ganzer Treffer)
    ("sitzung", re.compile(r"https?://(?:claude\.ai/(?:code|chat|share)|chatgpt\.com/(?:c|share|codex/tasks))"
                            r"/[^\s<>\"']+", re.I), None),
    ("privater_schluessel",
     re.compile(_PEM + r"(?:[\s\S]*?-----END (?:[A-Z0-9]+ )*PRIVATE KEY-----|[A-Za-z0-9+/=\s\\]*)"), None),
    ("anthropic_key", re.compile(r"(?<![\w-])sk-ant-[A-Za-z0-9_-]{16,}"), None),
    ("openai_key", re.compile(r"(?<![\w-])sk-(?!ant-)[A-Za-z0-9_-]{20,}"), None),
    ("github", re.compile(r"(?<![\w])(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"), None),
    ("aws_key", re.compile(r"(?<![A-Za-z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}(?![A-Za-z0-9])"), None),
    ("jwt", re.compile(r"(?<![\w-])eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), None),
    ("authorization",
     re.compile(r"(?i)\b((?:proxy-)?authorization\\?[\"']?\s*[:=]\s*\\?[\"']?)"
                r"((?:bearer|basic|token|digest)\s+)?+(?!<REDACTED)(?![-`])([^\s\"'\\,;`<>]+)"), r"\1\2" + PLACEHOLDER.format("authorization")),
    ("verbindung",
     re.compile(r"\b([a-z][a-z0-9+.-]*://[^:/@\s\"'<>]+:)(?!<REDACTED)([^@\s\"'/<>]+)@"), r"\1" + PLACEHOLDER.format("verbindung") + "@"),
    ("zuweisung",
     re.compile(rf"(?i)\b({SECRET_NAME})(\\?[\"']?\s*[:=]\s*)"
                r"(\\\"(?:[^\"\\]|\\[^\"])*\\\"|\"[^\"\n]*\"|'[^'\n]*'|(?![\w.]*[(\[])[^\s\"'`,;&(){}\[\]<>\\]+)"), "zuweisung"),
    ("email", re.compile(r"(?<![\w.%+-])([A-Za-z0-9._%+-]+)@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})(?![\w-])"), "email"),
    ("home_pfad", re.compile(r"(?<![\w.-])/" + r"Users/[^/\s\"'<>:`\\]+"), "~"),
    ("home_pfad", re.compile(r"(?<![\w])-Users-[A-Za-z0-9_]+"), "-~"),
]


def _home_patterns():
    """Das echte HOME, wenn es nicht unter /Users liegt (Linux)."""
    home = os.path.expanduser("~").rstrip("/")
    if home and home != "/" and not home.startswith("/Users/"):
        return [("home_pfad", re.compile(r"(?<![\w.-])" + re.escape(home) + r"(?![\w.-])"), "~")]
    return []


def email_allowed(local, domain):
    labels = domain.lower().split(".")
    return ("noreply" in local.lower() or "no-reply" in local.lower() or "noreply" in labels
            or "example" in labels or local.lower() == "git"
            or labels[-1] in ("png", "jpg", "jpeg", "gif", "svg", "webp"))


def _value_ok(v):
    """Wert einer Zuweisung, der kein Geheimnis ist (leer, Platzhalter, Variable)."""
    inner = v.strip("\\").strip("\"'").strip("\\")
    return (inner.lower() in SKIP_VALUES or inner.startswith("<REDACTED") or inner.startswith("$")
            or inner.startswith("<") or set(inner) <= {"*", "x", "X", "."})


def _sub(rule, rx, repl, text, counts):
    if rule == "zuweisung":
        def f(m):
            if _value_ok(m.group(3)):
                return m.group(0)
            counts[rule] = counts.get(rule, 0) + 1
            return m.group(1) + m.group(2) + PLACEHOLDER.format(rule)
    elif rule == "email":
        def f(m):
            if email_allowed(m.group(1), m.group(2)):
                return m.group(0)
            counts[rule] = counts.get(rule, 0) + 1
            return PLACEHOLDER.format(rule)
    else:
        def f(m):
            counts[rule] = counts.get(rule, 0) + 1
            return m.expand(repl) if repl else PLACEHOLDER.format(rule)
    return rx.sub(f, text)


def redact_text(text, counts=None):
    """Bereinigter Text; counts (dict) wird je Regel hochgezaehlt."""
    counts = {} if counts is None else counts
    for rule, rx, repl in PATTERNS + _home_patterns():
        text = _sub(rule, rx, repl, text, counts)
    return text


def redact_obj(obj, counts=None):
    """JSON-Wert rekursiv bereinigen; Werte unter Schluesseln wie password/token ganz ersetzen."""
    counts = {} if counts is None else counts
    if isinstance(obj, str):
        return redact_text(obj, counts)
    if isinstance(obj, list):
        return [redact_obj(v, counts) for v in obj]
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            nk = redact_text(k, counts) if isinstance(k, str) else k
            rule = ("authorization" if isinstance(k, str) and AUTH_KEY_RE.match(k)
                    else "zuweisung" if isinstance(k, str) and SECRET_KEY_RE.match(k) else None)
            secret = (isinstance(v, str) and not _value_ok(v)) or (isinstance(v, (int, float)) and not isinstance(v, bool))
            if rule and secret:
                counts[rule] = counts.get(rule, 0) + 1
                out[nk] = PLACEHOLDER.format(rule)
            else:
                out[nk] = redact_obj(v, counts)
        return out
    return obj


def redact_jsonl(text, counts=None):
    """Zeilenweise: gueltiges JSON strukturiert, sonst als Text."""
    counts = {} if counts is None else counts
    out = []
    for line in text.splitlines():
        try:
            out.append(json.dumps(redact_obj(json.loads(line), counts), ensure_ascii=False))
        except ValueError:
            out.append(redact_text(line, counts))
    return "\n".join(out) + ("\n" if out else "")


def is_secret(counts):
    return sorted(r for r in counts if r in SECRET_RULES and counts[r])


def scan_text(text):
    """[(zeile, regel)] ohne Werte."""
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        c = {}
        redact_text(line, c)
        found += [(n, r) for r in RULES if c.get(r)]
    return found


# --- CLI ------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(prog="redact.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("apply"); p.add_argument("pfad"); p.add_argument("--out", required=True); p.add_argument("--jsonl", action="store_true")
    p = sub.add_parser("scan"); p.add_argument("pfade", nargs="+")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "apply":
            text = open(a.pfad, encoding="utf-8", errors="replace").read()
            counts = {}
            res = (redact_jsonl if a.jsonl or a.pfad.endswith(".jsonl") else redact_text)(text, counts)
            with open(a.out, "w", encoding="utf-8") as f:
                f.write(res)
            print(json.dumps({"pfad": a.pfad, "out": a.out, "regeln": counts, "schluessel_oder_token": is_secret(counts)},
                             indent=2, ensure_ascii=False))
            return 0
        funde = []
        for p in a.pfade:
            funde += [{"datei": p, "zeile": n, "regel": r}
                      for n, r in scan_text(open(p, encoding="utf-8", errors="replace").read())]
        print(json.dumps({"funde": funde}, indent=2, ensure_ascii=False))
        return 1 if funde else 0
    except OSError as e:
        print(json.dumps({"fehler": f"{e.filename}: {e.strerror}"}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())
