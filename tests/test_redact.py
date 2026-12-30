"""redact.py: jede Regel positiv und negativ, Zaehlung, keine Werte in Berichten.

Testwerte werden zusammengesetzt, damit diese Datei selbst keinen Fund fuer preflight enthaelt.
"""
import json, os, subprocess, sys, tempfile, shutil, unittest

from helpers import REDACT
import redact

AT = "@"
GH = "".join(("ghp_", "A1b2C3d4" * 5))
SK_ANT = "sk-" + "ant-api03-" + "Zq9" * 10
SK = "sk-" + "proj-" + "Yx8" * 10
AKIA = "AKIA" + "Q7" * 8
JWT = "eyJ" + "hbGciOiJIUzI1NiJ9" + ".eyJ" + "zdWIiOiIxMjM0NTY3ODkwIn0" + ".Sfl" + "KxwRJSMeKKF2QT4"
PEM = "\n".join(("-----BEGIN " + "RSA PRIVATE KEY-----", "MIIEowIBAAKCAQEA", "-----END RSA PRIVATE KEY-----"))
MAIL = "alice.b" + AT + "firma-mail.de"
HOME = "/" + "Users/alice"


def red(text):
    c = {}
    return redact.redact_text(text, c), c


class Rules(unittest.TestCase):
    def check(self, text, rule, secret):
        out, c = red(text)
        self.assertNotIn(secret, out)
        self.assertIn(f"<REDACTED:{rule}>", out)
        self.assertEqual(c.get(rule), 1, c)
        self.assertEqual(redact.redact_text(out), out, "idempotent")
        self.assertEqual(redact.scan_text(out), [], "bereinigter Text ist sauber")
        return out

    def test_session_urls(self):
        for route in ("claude.ai/code", "claude.ai/chat", "chatgpt.com/c", "chatgpt.com/codex/tasks"):
            self.check("https://" + route + "/private-entry", "sitzung", "private-entry")

    def test_private_key(self):
        self.check(f"vorher\n{PEM}\nnachher", "privater_schluessel", "MIIEow")

    def test_private_key_without_end(self):
        out, c = red("-----BEGIN " + "OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXk")
        self.assertNotIn("b3BlbnNzaC1rZXk", out)
        self.assertEqual(c, {"privater_schluessel": 1})

    def test_github_tokens(self):
        for p in ("ghp_", "gho_", "ghu_", "ghs_"):
            tok = p + "Z9y8" * 9
            self.check(f"export X={tok} ok", "github", tok)
        pat = "github_" + "pat_" + "11ABC" * 8
        self.check(f"pat {pat}", "github", pat)

    def test_anthropic_and_openai(self):
        out = self.check(f"key {SK_ANT} end", "anthropic_key", SK_ANT)
        self.assertNotIn("openai_key", out)
        self.check(f"key {SK} end", "openai_key", SK)

    def test_aws_and_jwt(self):
        self.check(f"id {AKIA} x", "aws_key", AKIA)
        self.check(f"tok {JWT} x", "jwt", JWT)

    def test_authorization_header(self):
        header = "Authorization: Bearer " + "abc123SECRET"
        out = self.check(f"curl -H '{header}'", "authorization", "abc123SECRET")
        self.assertIn(header.removesuffix("abc123SECRET"), out)

    def test_assignments(self):
        cases = [
            ("password", "=", "hunter2x", ""),
            ("DB_SECRET", ": ", "s3cr3tv", ""),
            ("GITHUB_TOKEN", "=", "tok123abc", '"'),
            ("api_key", " = ", "k-998877", "'"),
        ]
        for key, sep, val, quote in cases:
            self.check(f"{key}{sep}{quote}{val}{quote}", "zuweisung", val)
        self.check(json.dumps(dict([("password", "pw-in-json")])), "zuweisung", "pw-in-json")

    def test_assignment_negatives(self):
        for text in ("max_tokens: 100", "token = os.environ['X']", "password" + "=", "secret: null",
                     "token=$GH_TOKEN", "password=<dein-passwort>", "secretary: Anna", "token_count 5"):
            out, c = red(text)
            self.assertEqual(c, {}, text)
            self.assertEqual(out, text)

    def test_connection_string(self):
        userinfo = "app:geheimPW"
        out = self.check(f"postgres://{userinfo}@db.local:5432/x", "verbindung", "geheimPW")
        self.assertIn("postgres://app:", out)
        out, c = red("https://db.local:5432/x")
        self.assertEqual(c, {})

    def test_email(self):
        self.check(f"schreib an {MAIL} bitte", "email", MAIL)

    def test_email_kept(self):
        for addr in ("noreply" + AT + "anthropic.com", "123+bot" + AT + "users.noreply.github.com",
                     "t" + AT + "example.invalid", "a" + AT + "example.com", "git" + AT + "github.com",
                     "no-reply" + AT + "firma.de", "icon" + AT + "2x.png"):
            out, c = red(f"x {addr} y")
            self.assertEqual(c, {}, addr)
            self.assertIn(addr, out)

    def test_home_path(self):
        encoded = HOME.replace("/", "-")
        out, c = red(f"cd {HOME}/Dev/app && ls ~/.claude/projects/{encoded}-Dev-app")
        self.assertEqual(out, "cd ~/Dev/app && ls ~/.claude/projects/-~-Dev-app")
        self.assertEqual(c, {"home_pfad": 2})
        out, c = red("/opt/Users/x und /tmp/a")
        self.assertEqual(c, {})

    def test_counts_per_rule(self):
        _, c = red(f"{MAIL} {MAIL} {GH} {HOME}/x")
        self.assertEqual(c, {"email": 2, "github": 1, "home_pfad": 1})
        self.assertEqual(redact.is_secret(c), ["github"])
        self.assertEqual(redact.is_secret({"email": 3, "home_pfad": 1}), [])

    def test_redact_obj_keys(self):
        c = {}
        payload = {"max_tokens": 5, "ok": True, HOME + "/f": [MAIL]}
        payload["Authorization"] = "Bearer xyz"
        payload["api_key"] = "k1"
        payload["token"] = 12345678
        o = redact.redact_obj(payload, c)
        self.assertEqual(o["Authorization"], "<REDACTED:authorization>")
        self.assertEqual(o["api_key"], "<REDACTED:zuweisung>")
        self.assertEqual(o["token"], "<REDACTED:zuweisung>")
        self.assertEqual(o["max_tokens"], 5)
        self.assertEqual(o["~/f"], ["<REDACTED:email>"])
        self.assertEqual(c.pop("authorization"), 1)
        self.assertEqual(c, {"zuweisung": 2, "home_pfad": 1, "email": 1})
        self.assertEqual(redact.scan_text(json.dumps(o)), [])

    def test_jsonl_keeps_invalid_lines(self):
        c = {}
        out = redact.redact_jsonl(json.dumps({"t": GH}) + "\nkein json " + MAIL + "\n", c)
        lines = out.splitlines()
        self.assertEqual(json.loads(lines[0]), {"t": "<REDACTED:github>"})
        self.assertEqual(lines[1], "kein json <REDACTED:email>")


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="redact-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def run_cli(self, *args):
        r = subprocess.run([sys.executable, REDACT, *args], capture_output=True, text=True)
        return r.returncode, r

    def test_scan_reports_without_value(self):
        p = os.path.join(self.tmp, "a.txt")
        with open(p, "w") as f:
            f.write(f"ok\nkey {GH}\nmail {MAIL}\n")
        code, r = self.run_cli("scan", p)
        self.assertEqual(code, 1)
        data = json.loads(r.stdout)
        self.assertEqual([(x["zeile"], x["regel"]) for x in data["funde"]], [(2, "github"), (3, "email")])
        self.assertNotIn(GH, r.stdout + r.stderr)
        self.assertNotIn(MAIL, r.stdout + r.stderr)

    def test_apply(self):
        p, o = os.path.join(self.tmp, "a.jsonl"), os.path.join(self.tmp, "b.jsonl")
        with open(p, "w") as f:
            f.write(json.dumps({"x": GH}) + "\n")
        code, r = self.run_cli("apply", p, "--out", o)
        self.assertEqual(code, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["regeln"], {"github": 1})
        with open(o) as f:
            self.assertNotIn(GH, r.stdout + f.read())


if __name__ == "__main__":
    unittest.main()
