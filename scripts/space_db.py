#!/usr/bin/env python3
"""Eigene Datenbank je Space im vorhandenen Entwicklungs-Container.

  space_db.py create --engine mssql|postgres --container <name> --settings <appsettings.json>
                     --key <ConnectionStrings-Schluessel> --target <db> [--empty]
  space_db.py drop   --engine mssql|postgres --container <name> --settings <appsettings.json>
                     --key <ConnectionStrings-Schluessel> --target <db>

Die Zugangsdaten kommen aus der Entwicklungskonfiguration des Repos (lokale,
nicht geheime Werte), damit hier keine zweite Kopie liegt. `create` kopiert die
Datenbank aus dieser Konfiguration (Schema und Testdaten), mit `--empty` legt es
eine leere an; die Migrationen des Branches laufen danach obendrauf. Existiert
das Ziel schon, bleibt es unangetastet. `drop` loescht nur Datenbanken, deren
Name mit dem Namen der Quelle plus Unterstrich beginnt, nie die Quelle selbst.
Antwort in JSON mit der Verbindungszeichenfolge fuer den Space.
"""
import argparse, json, re, subprocess, sys

DATA = "/var/opt/mssql/data"


def conn_from_settings(path, key):
    text = open(path, encoding="utf-8-sig").read()
    data = json.loads(re.sub(r"^\s*//.*$", "", text, flags=re.M))
    raw = data["ConnectionStrings"][key]
    parts = dict(p.split("=", 1) for p in raw.split(";") if "=" in p)
    return raw, {k.strip().lower(): v for k, v in parts.items()}


def with_database(raw, db):
    out, done = [], False
    for p in raw.split(";"):
        k = p.split("=", 1)[0].strip().lower()
        if k in ("database", "initial catalog"):
            out.append(f"{p.split('=', 1)[0]}={db}")
            done = True
        elif p:
            out.append(p)
    if not done:
        out.append(f"Database={db}")
    return ";".join(out)


def run(args, input_=None):
    r = subprocess.run(args, capture_output=True, text=True, input=input_)
    if r.returncode != 0:
        raise SystemExit(f"{' '.join(args[:4])} ...: {(r.stderr or r.stdout).strip()[:400]}")
    return r.stdout


def sqlcmd(container, user, pw, query):
    return run(["docker", "exec", container, "/opt/mssql-tools18/bin/sqlcmd", "-S", "localhost",
                "-U", user, "-P", pw, "-C", "-b", "-h", "-1", "-W", "-Q", f"SET NOCOUNT ON; {query}"])


def psql(container, user, db, query):
    return run(["docker", "exec", container, "psql", "-U", user, "-d", db, "-v",
                "ON_ERROR_STOP=1", "-tAc", query])


def guard(source, target):
    if target == source or not target.startswith(source + "_"):
        raise SystemExit(f"'{target}' ist keine Space-Datenbank von '{source}'; nichts getan.")


def create(a, raw, c):
    source = c.get("database") or c.get("initial catalog")
    guard(source, a.target)
    if a.engine == "mssql":
        user, pw = c.get("user id"), c.get("password")
        exists = sqlcmd(a.container, user, pw, f"SELECT COUNT(*) FROM sys.databases WHERE name = N'{a.target}'").strip()
        if exists != "0":
            return "vorhanden"
        if a.empty:
            sqlcmd(a.container, user, pw, f"CREATE DATABASE [{a.target}]")
            return "leer angelegt"
        bak = f"{DATA}/{a.target}.bak"
        sqlcmd(a.container, user, pw, f"BACKUP DATABASE [{source}] TO DISK = N'{bak}' WITH COPY_ONLY, INIT")
        files = sqlcmd(a.container, user, pw,
                       f"SELECT name, type_desc FROM sys.master_files WHERE database_id = DB_ID(N'{source}')")
        moves = []
        for line in files.splitlines():
            bits = line.split()
            if len(bits) < 2:
                continue
            ext = "ldf" if bits[-1] == "LOG" else "mdf"
            moves.append(f"MOVE N'{bits[0]}' TO N'{DATA}/{a.target}_{bits[0]}.{ext}'")
        sqlcmd(a.container, user, pw,
               f"RESTORE DATABASE [{a.target}] FROM DISK = N'{bak}' WITH {', '.join(moves)}")
        run(["docker", "exec", a.container, "rm", "-f", bak])
        return f"Kopie von {source}"
    user = c.get("username") or c.get("user id")
    exists = psql(a.container, user, "postgres", f"SELECT 1 FROM pg_database WHERE datname = '{a.target}'").strip()
    if exists:
        return "vorhanden"
    run(["docker", "exec", a.container, "createdb", "-U", user, "-O", user, a.target])
    if a.empty:
        return "leer angelegt"
    run(["docker", "exec", a.container, "sh", "-c",
         f"pg_dump -U '{user}' '{source}' | psql -q -U '{user}' -d '{a.target}' -v ON_ERROR_STOP=1"])
    return f"Kopie von {source}"


def drop(a, raw, c):
    source = c.get("database") or c.get("initial catalog")
    guard(source, a.target)
    if a.engine == "mssql":
        user, pw = c.get("user id"), c.get("password")
        sqlcmd(a.container, user, pw,
               f"IF DB_ID(N'{a.target}') IS NOT NULL BEGIN ALTER DATABASE [{a.target}] SET SINGLE_USER "
               f"WITH ROLLBACK IMMEDIATE; DROP DATABASE [{a.target}]; END")
    else:
        user = c.get("username") or c.get("user id")
        psql(a.container, user, "postgres", f'DROP DATABASE IF EXISTS "{a.target}" WITH (FORCE)')
    return "geloescht"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["create", "drop"])
    ap.add_argument("--engine", required=True, choices=["mssql", "postgres"])
    ap.add_argument("--container", required=True)
    ap.add_argument("--settings", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--target", required=True)
    ap.add_argument("--empty", action="store_true")
    a = ap.parse_args()
    raw, c = conn_from_settings(a.settings, a.key)
    state = (create if a.cmd == "create" else drop)(a, raw, c)
    print(json.dumps({"database": a.target, "status": state,
                      "connection": with_database(raw, a.target)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
