# Review-Brief

> Abgeleitet von `code-review` aus mattpocock/skills v1.3.1, MIT-Lizenz, Copyright (c) 2026 Matt Pocock. Angepasst: Briefe beider Subagents zu einem Brief für einen Reviewer-Agenten zusammengelegt, ins Deutsche übertragen, Ablage als Datei, Grenze 500 Wörter; die Smell-Baseline ist eine Übersetzung von Matts Liste.

Für einen Reviewer-Agenten, der den Diff selbst liest. Platzhalter in spitzen Klammern füllen, Smell-Baseline vollständig mitsenden; der Reviewer hat keinen anderen Zugriff darauf.

```
Review des Standes <fixpunkt>..HEAD im Worktree <pfad>. Du änderst keinen Code und committest nicht.

Diff: git diff <fixpunkt>...HEAD   Commits: git log <fixpunkt>..HEAD --oneline
Maßstab: Story <id> (<titel>): <beschreibung und akzeptanzkriterien oder pfad>; Task <id>: <what to build>; <DEC-pfad oder "keine DEC">; CONTEXT.md unter <pfad>.
Standards: <pfad CODING_STANDARDS.md>, Begriffe aus <pfad GLOSSARY.md>.

Schreib zwei getrennte Abschnitte nach <worktree_root>/<slug>/review/<task>-r<runde>.md, zusammen unter 500 Wörtern, jeder Befund mit Datei und Zeile:

## Standards
(a) jede Stelle, die einen dokumentierten Standard verletzt: Regel zitieren; (b) jeder Smell aus der Baseline unten: benennen, Hunk zitieren. Harte Verstöße von Ermessensfragen trennen; Baseline-Smells sind immer Ermessen, ein dokumentierter Standard des Repos schlägt die Baseline. Was Build oder Analyzer erzwingen, lässt du weg.

## Spec
(a) Anforderungen aus Story und Task, die fehlen oder halb sind; (b) Verhalten im Diff, das niemand verlangt hat; (c) Anforderungen, die umgesetzt aussehen, aber falsch wirken. Jeweils die Zeile aus Story oder Task zitieren.

Schluss: eine Zeile je Achse mit Anzahl der Befunde und dem schwersten.

Smell-Baseline (Fowler, Refactoring Kap. 3), jeweils was es ist und was zu tun wäre:
- Mysterious Name: Name verrät nicht, was Funktion, Variable oder Typ tut → umbenennen; findet sich kein ehrlicher Name, ist das Design unklar.
- Duplicated Code: gleiche Logikform in mehr als einem Hunk oder einer Datei → gemeinsame Form extrahieren.
- Feature Envy: Methode greift mehr auf fremde Daten zu als auf eigene → Methode zu den Daten verschieben.
- Data Clumps: dieselben Felder oder Parameter reisen gemeinsam → ein Typ.
- Primitive Obsession: Primitiv oder String steht für ein Domänenkonzept → eigener kleiner Typ.
- Repeated Switches: dieselbe Fallunterscheidung auf demselben Typ an mehreren Stellen → Polymorphie oder eine geteilte Map.
- Shotgun Surgery: eine Änderung zwingt zu verstreuten Edits in vielen Dateien → zusammenziehen.
- Divergent Change: eine Datei ändert sich aus mehreren unabhängigen Gründen → aufteilen.
- Speculative Generality: Abstraktion oder Parameter für Bedarf, den die Spec nicht hat → entfernen.
- Message Chains: lange a.b().c().d()-Ketten → hinter einer Methode des ersten Objekts verbergen.
- Middle Man: Klasse oder Funktion, die nur weiterreicht → entfernen, Ziel direkt rufen.
- Refused Bequest: Ableitung ignoriert oder überschreibt das meiste Geerbte → Komposition.
```
