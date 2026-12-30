---
name: analyze
description: "Einen Vorfall analysieren, dessen Ursache offen ist: Quellen sichern, Zeitachse, Hypothesen mit Belegen, Ergebnis als Bug-Befund und, wenn es andere Stellen betrifft, als Risiko-Notiz. Ohne Fix; der Übergang in /bugfix wird angeboten."
argument-hint: "Vorfall in einem Satz, Quelle (Logs, Foto, Gerät, Meldung)"
disable-model-invocation: true
---

# Analyze

Für Vorfälle wie ein Foto eines Fehlerfensters, ein Dienst, der nachts nicht startete, eine Seite, die leer bleibt. Ziel ist nicht der Fix, sondern eine belegte Ursache oder eine belegte Eingrenzung, so festgehalten, dass sie eine Session überlebt. Eine Hypothese ohne Beleg heißt in jedem Ergebnis "Annahme".

Lies die Konfiguration `WORKFLOW_CONFIG` (Fallback `config/workflow.toml`) (Repo, `checkout`), das `GLOSSARY.md` des Repos (Overlay oder committet) und die bekannten Risiken: mit Wiki (`~/Dev/Wiki/CLAUDE.md` existiert) dessen Risiko-Index, sonst `docs/agents/risks.md` des Repos. Ein bekanntes Risiko wird ergänzt, nicht neu angelegt.

## 1. Quellen sichern

Alles, was der Vorfall hinterlassen hat, an einen Ort, bevor es verschwindet: `~/Dev/Scratch/<slug>/` (nie ins Repo). Logs vom Gerät, Server oder aus der lokalen Umgebung, Fotos, Meldungstext mit Datum und Uhrzeit, Versionsstände (Release, Commit), Konfiguration. Secrets dabei durch `<REDACTED>` ersetzen.

Fertig, wenn eine Liste der Quellen mit Pfad und Zeitstempel in deiner Antwort steht.

## 2. Zeitachse und Fakten

Aus den Quellen eine Zeitachse: was ist wann belegt passiert, mit Zeile und Datei als Beleg. Davon getrennt, was fehlt (keine Logzeile, Lücke, Neustart). Code lesen erst jetzt, gezielt entlang der Zeitachse, mit Glossar-Begriffen.

Fertig, wenn jede Aussage in der Zeitachse einen Beleg hat oder als Lücke markiert ist.

## 3. Hypothesen

Drei bis fünf, geordnet, jede falsifizierbar: "Wenn X die Ursache ist, dann zeigt sich Y in Quelle Z." Für jede: welcher Beleg sie stützt, welcher ihr widerspricht, womit man sie prüfen könnte (lokale Nachstellung, Instrumentierung, Nachfrage beim Melder). Dem Menschen vorlegen; er kennt oft Fakten, die neu ordnen.

Wo eine Prüfung lokal in Minuten möglich ist (Nachstellung, Test, Screenshot), führe sie durch und trage das Ergebnis ein. Was nur in der Zielumgebung prüfbar ist, wird als nächster Schritt formuliert, nicht geraten.

Fertig, wenn jede Hypothese einen Status hat: belegt, widerlegt, offen mit Prüfweg.

## 4. Ergebnis festhalten

1. **Bug-Befund** `~/Dev/Scratch/<slug>/bug.md` im Format der Tracker-Doku (`~/Dev/agent-workflows/workflow/docs/trackers/local.md`): Titel = Symptom aus Nutzersicht, Beschreibung = Zeitachse und Hypothesen mit Status, Repro-Schritte = was reproduziert oder noch nicht, `**Status:** ready-for-agent`. `/bugfix` übernimmt ihn in den Feature-Root seines Spaces.
2. **Risiko-Notiz**, wenn der Vorfall andere Stellen oder Repos betreffen kann: mit Wiki nach dessen Regeln, sonst ein Abschnitt in `docs/agents/risks.md` des Repos (committet oder Overlay) mit Datum, Kernaussage, Belegen als Pfade, Hypothesen mit Status, nächstem Prüfschritt. Bestehendes Risiko: Abschnitt mit Datum ergänzen. Keine Log-Dumps.

Fertig, wenn der Pfad des Befunds und gegebenenfalls der Notiz feststehen. Dann frag den Menschen: Ursache belegt und reproduzierbar? Dann `/bugfix ~/Dev/Scratch/<slug>/bug.md`. Sonst: welcher Prüfschritt zuerst.
