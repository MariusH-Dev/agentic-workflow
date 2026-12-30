# Agent Workflow

**Ein eigener Git-Worktree pro Aufgabe, ein zweites Modell fürs Review und eine bewusste Freigabe vor dem Push.**

Ich habe Agent Workflow für die Zusammenarbeit mit Claude Code und Codex entwickelt. Die Python-Werkzeuge richten Arbeitsverzeichnisse ein, protokollieren Entscheidungen und prüfen die Größe einer Änderung. Die Skills beschreiben, wann die Agenten nachfragen, was sie testen und wann sie die Arbeit zurückgeben.

Dies ist die **öffentliche Version** meines Workflows. Die Demo läuft direkt nach dem Klonen. Für ein eigenes Projekt hinterlegst du deine Repository-Pfade, Basisbranches und Testbefehle in einer [lokalen Konfiguration](docs/setup.md#eigene-konfiguration). Je nach Team und Infrastruktur kannst du auch die Rollen im Review, die verwendeten Ports und die Regeln für Pull Requests anpassen.

[Lokale Demo](#lokale-demo) · [Einrichtung](docs/setup.md) · [Ablauf](docs/workflow.md) · [Befehle](docs/cheatsheet.md)

## Lokale Demo

Für die Demo reichen **Python 3.11 oder neuer und Git** unter macOS oder Linux. Im Projektverzeichnis ausführen.

```sh
python3 -B examples/shipping.py
```

Ein Shop erlässt ab 50 Euro die Versandkosten. Die ersten Tests mit 49 und 51 Euro bestehen auch dann, wenn die Implementierung `>` statt `>=` verwendet. Der zusätzliche Test mit genau 50 Euro deckt den Fehler auf.

```text
Ab 50 Euro ist der Versand kostenlos. Darunter kostet er 4 Euro.
G5  pass  Die Beispiele mit 49 € und 51 € stimmen.
G6  fail  50 € ergaben 4 € Versand, erwartet waren 0 €.
G6  pass  Alle drei Beträge stimmen nach der Korrektur.
G8  pass  2 von 60 Codezeilen.
Der Hauptzweig ist unverändert. Kein Push, kein Merge.
```

Das erste `fail` gehört zum Beispiel. Der Prozess endet erfolgreich, wenn er den Fehler reproduziert, die Korrektur bestätigt und beide Ergebnisse im Protokoll wiederfindet.

[Das Beispiel](examples/shipping.py) erzeugt ein temporäres Repository und einen echten Git-Worktree. Ein deterministisches Skript übernimmt die Rollen der Agenten. Es nutzt die Werkzeuge dieses Projekts für zwei lokale Commits, das Prüfprotokoll und das Zeilenbudget. Es startet keine Modelle, braucht keinen GitHub-Account und räumt das temporäre Verzeichnis danach auf.

## Was passiert bei einem Feature?

| Schritt | Wer übernimmt? | Was liegt danach vor? |
| --- | --- | --- |
| Anforderungen klären | Mensch und planender Agent | Abnahmekriterien, offene Fragen und kleine, prüfbare Tickets |
| Arbeitsumgebung anlegen | [Space-Werkzeug](tools/space.py) | Ein Worktree je beteiligtem Repository, eigene Ports und optional eine eigene Entwicklungsdatenbank |
| Implementieren | Claude Code | Tests, Code und ein lokaler Commit im Worktree |
| Gegenprüfen | Codex | Befunde zu Verhalten und Codequalität, bei Bedarf eine weitere Review-Runde |
| Umfang prüfen | [PR-Größenprüfung](scripts/pr_size.py) | Geänderte Zeilen getrennt nach Produktcode, Tests, Dokumentation und generierten Dateien |
| Freigeben | Mensch | Entscheidung über den Push, danach Review und Merge des Pull Requests |

Ein **Space** fasst die Worktrees, den Auftrag und die Entscheidungen einer Aufgabe zusammen. Für eine kleine, klar begrenzte Änderung genügt das Profil `solo` mit einem Worktree und optionalem Review. Das Profil `feature` trennt Planung, Implementierung und Review und unterstützt mehrere Repositories.

### Was erzwingt der Code?

Der [Ablauf](docs/workflow.md) unterscheidet 13 Prüfpunkte. Das Werkzeug verweigert zum Beispiel den regulären Abbau eines Worktrees mit ungesicherten Änderungen. Die Größenprüfung liefert dagegen nur das Ergebnis `ueber_budget`. Der aufrufende Skill entscheidet, wie es weitergeht. Push-Freigabe und Merge bleiben menschliche Entscheidungen. Technische Beschränkungen der Schreibrechte gehören in die Regeln des jeweiligen Git-Hosters.

## Eigene Projekte einrichten

Das vollständige Plugin ist für **Herdr unter macOS** ausgelegt. Die [Einrichtung](docs/setup.md) beschreibt die Voraussetzungen und die Verknüpfung der Skills. Die [Konfigurationsreferenz](docs/space-tool.md) erklärt, wie Branches, Ports, Tests und Budgets pro Repository festgelegt werden.

- **Privat konfigurieren.** Mit `WORKFLOW_CONFIG` auf eine eigene TOML-Datei außerhalb des Repositorys zeigen. [Die Vorlage](config/workflow.toml) enthält die Standardwerte.
- **Aufgaben verwalten.** Der [lokale Tracker](docs/trackers/local.md) speichert die Arbeitsaufträge im Space. Der optionale [GitHub-Tracker](docs/github-tracker.md) verbindet Tickets mit Issues, Projects und Pull Requests.
- **Mit Aufzeichnungen umgehen.** Prüfentscheidungen werden im Space protokolliert. Der Export von [Snapshots](docs/agent-artifacts.md) und die Übernahme von Sitzungsdaten benötigen eine ausdrückliche Auswahl. Vor einer Weitergabe die Inhalte selbst prüfen.

Für die Befehlsübersicht lässt sich nach der Einrichtung ein Tastenkürzel in `~/.config/herdr/config.toml` hinterlegen.

```toml
[[keys.command]]
key = "prefix+shift+w"
type = "shell"
command = "herdr plugin pane open --plugin workflow --entrypoint cheatsheet"
```

## Tests

```sh
python3 -I -m unittest discover -s tests -v
```

Die Tests verwenden temporäre Git-Repositories und lokale Ersatzprogramme für Herdr, GitHub CLI und Docker. Für Änderungen an der Integration ist zusätzlich ein Durchlauf in einer eigenen Entwicklungsumgebung sinnvoll.

## Lizenz und Herkunft

[MIT](LICENSE) · Marius Hübbertz

Die Workflow-Skills bauen auf [Matt Pococks Skills](https://github.com/mattpocock/skills) auf. [NOTICE.md](NOTICE.md) dokumentiert die übernommenen und angepassten Teile einschließlich der Anteile von HumanLayer. Die zugehörigen Lizenztexte stehen in [LICENSES](LICENSES/).
