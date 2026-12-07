---
name: markdown-status-lifecycle
description: >-
  Prüft und verwaltet einen bereits vorhandenen Status 'draft', 'ready', 'approved' 
  oder 'done' im YAML-Frontmatter von Markdown-Dateien. Verwenden bei geplanten 
  Änderungen, nach Änderungen vorhandener SemVer-Versionsnummern sowie nach 
  dokumentierter Prüfung, ausdrücklicher Freigabe oder Abschluss des Dokuments oder Vorhabens. Keine neuen Metadaten 
  anlegen und keine Versionsnummern ändern.
---

# Markdown Status Lifecycle

## Zweck und Geltungsbereich

Überspringe Dateien mit anderen Endungen als `.md` oder `.markdown` unverändert und ohne ihren Inhalt zu lesen. Das Hilfsskript meldet dafür `result: skipped`, `reason: not_markdown` und Exitcode 0.

Verwalte ausschließlich den **bereits vorhandenen** Schlüssel `status` mit den Werten `draft`, `ready`, `approved` und `done` im obersten YAML-Frontmatter einer Markdown-Datei (`.md`, `.markdown`). Ohne Frontmatter oder ohne `status` **überspringen**: keinen Status und kein Frontmatter anlegen. Andere Felder sind nicht erforderlich.

Ändere bei einem zulässigen Übergang nur den Wert von `status`. Erhalte alle anderen Bytes einschließlich Dokumentinhalt, sonstiger Metadaten und Zeilenenden. Bei doppelt vorkommendem oder ungültigem Status keine Änderungen vornehmen; Befund melden.

Erkannt wird nur eine einfache Skalarform des Schlüssels auf oberster Ebene des Frontmatter, ohne Einrückung: `status: <Wert>` direkt oder in einfachen beziehungsweise doppelten Anführungszeichen, optional mit Inline-Kommentar. Blockskalare, verschachtelte Zuordnungen und andere nicht erkannte Schreibweisen führen zum Überspringen mit `missing_status`. Ist der Schlüssel auf oberster Ebene vorhanden, sein Wert aber unlesbar, unzulässig oder mehrfach definiert, bricht das Skript mit Exitcode 2 ab. Für manuelle Statusänderungen gilt dieselbe Formregel.

Die Statuswerte bezeichnen einen allgemeinen Bearbeitungs- und Freigabezyklus:

- `draft`: In Bearbeitung beziehungsweise nach einer inhaltlichen Änderung erneut zu prüfen.
- `ready`: Die für diese Datei geltenden Prüfbedingungen wurden nachweislich erfüllt oder der Übergang wurde von einer zuständigen menschlichen Person angeordnet; eine gegebenenfalls erforderliche Freigabe steht aus.
- `approved`: Die geprüfte Fassung wurde durch die dafür zuständige Person ausdrücklich freigegeben.
- `done`: Das Dokument bzw. das Vorhaben ist abgeschlossen und bedarf keiner weiteren Bearbeitung oder Freigabe; nach einer inhaltlichen Änderung gilt es erneut zu prüfen (Rücksprung auf `draft`).

Der Skill führt keine Prüfungen des Dokumentinhalts selbst durch, entscheidet nicht über Freigaben und verwaltet keine Versionsnummern. Er setzt auch keinen bestimmten Projektprozess, keine festgelegte Dokumentvorlage und keinen anderen Skill voraus. Übergänge darf er auf Basis des Arbeitskontexts vorschlagen; ausführen nur über die definierten Übergänge und Nachweise.

## Auslöser und Entscheidungsgrundlagen

Eine Änderung einer vorhandenen semantischen Versionsnummer ist ein **Prüfanlass**, jedoch keine ausreichende Grundlage für einen Statuswechsel. Auch eine PATCH-Änderung kann inhaltlich sein. Die Art der tatsächlichen Änderung ist unabhängig von der Versionsstufe zu beurteilen:

- **formal**: keine Änderung an Inhalt, Bedeutung oder geltenden Prüf- und Freigabebedingungen; Status bleibt unverändert.
- **inhaltlich**: Änderungen an Inhalt, Bedeutung oder geltenden Prüf- und Freigabebedingungen; vorhandene Prüfergebnisse bzw. Freigaben müssen für die neue Fassung erneut bewertet werden.
- **unklar**: Status nicht ändern; Einstufung klären.

Die Übergangstabelle ist die maßgebliche Regel; alle übrigen Abschnitte ergänzen sie, ohne sie einzuschränken.

| Ereignis | Bisheriger Status | Neuer Status | Voraussetzung |
| --- | --- | --- | --- |
| Rein formale Änderung | `draft`, `ready`, `approved`, `done` | Unverändert | Änderungsart `formal` |
| Inhaltliche Änderung | `draft`, `ready`, `approved`, `done` | `draft` | Änderungsart `substantive`; vorab mit `prepare`, nachträglich mit `prepare` oder `changed` |
| Nachweislich abgeschlossene, erfolgreiche Prüfung | `draft` | `ready` | Externer Prüfnachweis oder ausdrückliche Anweisung einer zuständigen Person |
| Ausdrückliche Freigabe der geprüften Fassung | `ready` | `approved` | Ausdrückliche menschliche Freigabe |
| Ausdrückliche Freigabe des Abschlusses | `approved` | `done` | Ausdrückliche menschliche Freigabe des Abschlusses; die Fassungsfreigabe liegt bereits vor |
| Abschluss des Dokuments oder Vorhabens | `ready` | `done` | Ausdrückliche menschliche Freigabe des Abschlusses; zusätzlich nur wenn keine gesonderte Fassungsfreigabe erforderlich ist oder dieselbe Entscheidung Fassung und Abschluss gemeinsam freigibt |


Bei einer **geplanten inhaltlichen Bearbeitung** kann der Rücksprung auf `draft` bereits **vor** der Änderung erforderlich sein — führe `prepare` daher erst unmittelbar vor der tatsächlichen Bearbeitung aus. Bereits erfolgte inhaltliche Änderungen, für die `prepare` nicht ausgeführt wurde, gleiche mit `prepare` oder `changed` nach. `changed` vergleicht bei angegebener `--previous-version` zusätzlich die Versionsnummern und lehnt einen Versionsrücklauf ab; ohne Versionsangabe wendet es nur die Änderungsart an.

## Regeln für `ready`, `approved` und `done`

Die Übergangstabelle nennt für jeden Übergang die genügende Voraussetzung. Darüber hinaus gilt:

- Sind die für eine Datei geltenden Prüfbedingungen unbekannt, gilt die Prüfung nicht als bestanden; ein externer Prüfnachweis muss die tatsächlich geltenden Bedingungen abdecken.
- `approved` und `done` verlangen eine ausdrückliche Freigabe einer zuständigen **menschlichen** Person — bei `approved` für genau die geprüfte Fassung, bei `done` für den Abschluss des Dokuments oder Vorhabens. Die eindeutige Freigabe im Gespräch genügt.
- Ein maschineller Prüfbericht, ein Versionssprung, Gesprächsschweigen oder eine Selbsteinschätzung des Agenten ersetzen keine menschliche Freigabe.
- Nimm keine selbständigen Änderungen an anderen Dateien, Prüfvorschriften oder Freigabenachweisen vor.

## Vorschläge aus dem Arbeitskontext

Du darfst Übergänge vorschlagen, wenn sich der Anlass eindeutig aus deiner Arbeit am Dokument oder aus dem Chatverlauf ergibt — zum Beispiel wenn in einem mit dem Dokument korrespondierenden Ticket (oder im Dokument selbst) die letzte Akzeptanzkriterien-Checkbox abgehakt wird und du deshalb `done` anbietest.

- Ein Vorschlag ändert nichts. Nenne Datei, beobachteten Anlass, vorgeschlagenen Status und den Befehl samt der dafür nötigen Nachweise.
- Führe den Befehl erst aus, wenn die zuständige Person dem Vorschlag ausdrücklich zustimmt. Diese Zustimmung gilt als ausdrückliche menschliche Freigabe im Sinne der Regeln.
- Ein Schweigen der zuständigen Person zu einem Vorschlag gilt nicht als Zustimmung; ohne ausdrückliche Freigabe darf der Übergang nicht ausgeführt werden.
- Rücksprünge auf `draft` darfst du auch selbst ausführen oder zunächst anbieten; welcher Übergang welche Zustimmung verlangt, regelt die Voraussetzung der Übergangstabelle — `ready` braucht sie nur auf dem Anweisungsweg.
- Ohne eindeutigen Anlass keinen Vorschlag; Unsicherheit benennen statt vorschlagen.

## Ablauf

1. Öffne die Markdown-Datei. Fehlen das oberste YAML-Frontmatter oder `status`, **überspringe** sie unverändert.
2. Validiere den vorhandenen Status. Bei mehreren oder ungültigen Einträgen nichts überschreiben.
3. Für eine Änderung bestimme deren Art. Bei geplanter inhaltlicher Änderung setze einen bestehenden Status `ready`, `approved` oder `done` mit `prepare` vorab auf `draft`; bei bereits erfolgter inhaltlicher Änderung gleiche dies mit `prepare` oder `changed` nach. Bei unklarer Änderungsart nicht raten.
4. Wenn ein **vorhandener SemVer-Wert** geändert wurde, kannst du `changed` zusätzlich mit `--previous-version` aufrufen; es prüft den Versionsvergleich und lehnt einen Rücklauf ab. Fehlt oder ist der aktuelle Wert unlesbar, entfällt der Vergleich (Vermerk im Bericht) und die Änderungsart wird dennoch angewandt. Schlägt der Vergleich wegen eines Versionsrücklaufs fehl, melde den Befund und gleiche den Status separat mit `changed --change-kind substantive` nach. Ohne Versionsangabe wendet `changed` nur die Änderungsart an.
5. Verwende `ready` auf Basis externer Prüfnachweise oder der Anweisung einer zuständigen Person, `approve` und `done` ausschließlich auf Basis der ausdrücklichen menschlichen Freigabe für Fassung beziehungsweise Abschluss des Dokuments oder Vorhabens.
6. Melde Datei, Anlass, alten und neuen Status, Begründung sowie `status_changed` und bei Simulation `would_change`. Nenne Versionswerte nur, wenn sie für die verwendete Aktion vorhanden und relevant sind.

## Optionales Hilfsskript

Bei verfügbarem Python 3 können mechanische Statusprüfungen und Übergänge mit [`scripts/status_lifecycle.py`](scripts/status_lifecycle.py) ausgeführt werden:

```bash
python3 scripts/status_lifecycle.py check dokument.md
python3 scripts/status_lifecycle.py prepare dokument.md --change-kind substantive
python3 scripts/status_lifecycle.py changed dokument.md --previous-version 0.3.1 --change-kind formal
python3 scripts/status_lifecycle.py changed dokument.md --change-kind substantive
python3 scripts/status_lifecycle.py ready dokument.md --criteria-verified --evidence "Prüfnachweis"
python3 scripts/status_lifecycle.py ready dokument.md --human-approved
python3 scripts/status_lifecycle.py approve dokument.md --human-approved
python3 scripts/status_lifecycle.py done dokument.md --human-approved
```

Alle Befehle benötigen nur ein vorhandenes `status`-Feld. `changed` wendet die Änderungsart direkt an; das optionale `--previous-version` vergleicht zusätzlich die Versionsnummern in einfacher Form `MAJOR.MINOR.PATCH` ohne führende Nullen sowie ohne Prerelease- oder Build-Anhang und bezeichnet die Versionsnummer vor der Änderung, etwa aus dem Änderungsverlauf oder dem Gespräch. Ist der aktuelle Wert fehlend oder unlesbar, entfällt der Vergleich mit dem Vermerk `current version not comparable` im Bericht; die Änderungsart wird dennoch angewandt. Fehlende Voraussetzungen führen zu einem `skipped`-Bericht auf stdout mit Exitcode 0 (`not_markdown`, `no_frontmatter`, `missing_status`). Ein ungültiger oder unlesbarer Status, ein ungültiges `--previous-version` oder ein Versionsrücklauf schlagen mit `Error: ...` auf stderr und Exitcode 2 fehl, ohne die Datei zu ändern.

Alle Befehle außer `check` akzeptieren `--expect-status` zur Prüfung des erwarteten bisherigen Status vor der Änderung; eine Abweichung schlägt mit Exitcode 2 fehl. Das Skript kennt nur `formal` und `substantive`; bei unklarer Änderungsart nicht aufrufen und die Einstufung erst klären. Es kann Änderungsarten nicht selbst ermitteln und überprüft die übergebenen Prüf- und Freigabenachweise **nicht** inhaltlich: Der aufrufende Agent muss sie tatsächlich ermitteln und prüfen. `--dry-run` führt keine Dateiänderung aus.
