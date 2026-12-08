---
name: markdown-status-lifecycle
description: >-
  Prüft und verwaltet einen bereits vorhandenen Status 'draft', 'ready', 
  'approved' oder 'done' im YAML-Frontmatter von Markdown-Dateien. Verwenden bei 
  Anordnung eines Statuswechsels, beim Vorschlagen eines Vorwärtsschritts aus dem 
  Gesprächsverlauf sowie nach inhaltlichen Änderungen zur erneuten Bewertung der 
  Statusgültigkeit. Keine neuen Metadaten anlegen und keine Versionsnummern ändern.
  Check or manage an existing frontmatter status (draft/ready/approved/done) in
  Markdown files; frontmatter status workflow, status gate, demote to draft.
---

# Markdown Status Lifecycle

## Zweck und Geltungsbereich

Überspringe Dateien mit anderen Endungen als `.md` oder `.markdown` unverändert und ohne ihren Inhalt zu lesen. Das Hilfsskript meldet dafür `result: skipped`, `reason: not_markdown` und Exitcode 0.

Verwalte ausschließlich den **bereits vorhandenen** Schlüssel `status` mit den Werten `draft`, `ready`, `approved` und `done` im obersten YAML-Frontmatter einer Markdown-Datei (`.md`, `.markdown`). Ohne Frontmatter oder ohne `status` **überspringen**: keinen Status und kein Frontmatter anlegen. Andere Felder sind nicht erforderlich.

Ändere bei einem zulässigen Übergang nur den Wert von `status`. Erhalte alle anderen Bytes einschließlich Dokumentinhalt, sonstiger Metadaten und Zeilenenden. Bei doppelt vorkommendem oder ungültigem Status keine Änderungen vornehmen; Befund melden.

Erkannt wird nur eine einfache Skalarform des Schlüssels auf oberster Ebene des Frontmatter, ohne Einrückung: `status: <Wert>` direkt oder in einfachen beziehungsweise doppelten Anführungszeichen, optional mit Inline-Kommentar. Auf den Doppelpunkt muss Leerzeichen oder Zeilenende folgen; `status:draft` ohne Leerzeichen ist in YAML kein Feld und wird übersprungen. Ein Inline-Kommentar braucht ein Leerzeichen vor dem `#`. Andere Schreibweisen des **Schlüssels** — eingerückt, in Anführungszeichen oder gar nicht vorhanden — gelten als fehlend und werden mit `missing_status` übersprungen: kein Frontmatter, kein Status. Blockskalare (`status: >`) und verschachtelte Zuordnungen (`status:` mit Unter-Schlüsseln) dagegen werden wie ein unlesbarer Wert behandelt: Das Skript bricht mit Exitcode 2 ab und ändert nichts. Für manuelle Statusänderungen gilt dieselbe Formregel.

Die vier Statuswerte bilden eine Vorwärts-Treppe:

```
draft → ready → approved → done
```

- `draft`: Entwurf oder zur erneuten Prüfung zurückgestuft.
- `ready`: Die für diese Datei geltenden Prüfbedingungen wurden erfüllt oder der Schritt wurde angeordnet; eine gegebenenfalls erforderliche Freigabe steht aus.
- `approved`: Die geprüfte Fassung wurde ausdrücklich freigegeben.
- `done`: Das Dokument bzw. das Vorhaben ist abgeschlossen und bedarf keiner weiteren Bearbeitung oder Freigabe.

Der Skill führt keine Prüfungen des Dokumentinhalts selbst durch und verwaltet keine Versionsnummern. Er entscheidet auch nicht über Freigaben — Vorwärtsschritte laufen nur über Anordnung oder ausdrücklich bestätigte Vorschläge.

## Die drei Wege zum Statuswechsel

### 1. Anordnung durch die zuständige Person

Ordnet die zuständige menschliche Person einen Statuswechsel ausdrücklich an, führe ihn aus — in jede Richtung, über beliebig viele Stufen (zum Beispiel `draft → done` oder `done → ready`). Die eindeutige Anordnung im Gespräch genügt als Nachweis; zusätzliche Prüfnachweise sind dafür nicht erforderlich. Nenne vor der Ausführung Datei, alten und neuen Status.

Gib bei der Ausführung immer `--evidence` mit dem Zitat der Anordnung oder einem klaren Verweis (Chatstelle, Ticket, Commit) mit. Das Skript erzwingt diesen Nachweis nicht, aber er macht die Anordnung im Bericht nachvollziehbar.

### 2. Vorwärtsschritt als Vorschlag

Du darfst einen Vorwärtsschritt (aufwärts, auch über Stufen hinweg) vorschlagen, wenn sich der Anlass eindeutig aus deiner Arbeit am Dokument oder aus dem Chatverlauf ergibt — zum Beispiel, wenn das Dokument eine Checkliste mit Prüf- oder Akzeptanzkriterien enthält und  die letzte Checkbox abgehakt wurde und du deshalb `done` anbietest.

- Ein Vorschlag ändert nichts. Nenne Datei, beobachteten Anlass, vorgeschlagenen Status und den Befehl samt der dafür nötigen Nachweise.
- Führe den Befehl erst aus, wenn die zuständige Person dem Vorschlag ausdrücklich zustimmt. Diese Zustimmung gilt als ausdrückliche menschliche Anordnung. Gib dann `--evidence` mit dem Zitat der Zustimmung mit.
- Ein Schweigen der zuständigen Person gilt nicht als Zustimmung.
- Ohne eindeutigen Anlass keinen Vorschlag; Unsicherheit benennen statt vorschlagen.

### 3. Bewertung nach inhaltlicher Änderung

Nach einer inhaltlichen Änderung — Änderung an Inhalt, Bedeutung oder den geltenden Prüf- und Freigabebedingungen — bewerte, ob der bisherige Status für die neue Fassung **weiterhin gelten** kann und **angemessen** ist:

- **Weiterhin gültig und angemessen**: Status unverändert. Das ist die Regel, wenn die Änderung die Grundlage der bisherigen Prüfung oder Freigabe nicht berührt.
- **Nicht mehr gültig oder nicht mehr angemessen**: Stufe `ready`, `approved` oder `done` selbsttätig auf `draft` zurück (Befehl `reopen`) und **melde die Rückstufung unaufgefordert** mit Datei, altem Status und Begründung.
- **Unklar**: Status nicht ändern und nicht raten; die Einstufung erst mit der zuständigen Person klären.

Richtwerte für die Einordnung:

- Rein formal — keine Statusaktion: Tippfehler, Rechtschreibung, Formatierung, Leerraum, Umbenennungen in Kommentaren.
- Inhaltlich — prüfen: geänderte Behauptungen, Zahlen, Zusagen, Beispiele mit Sachentscheidung, sowie Änderungen an den Prüf- oder Freigabebedingungen selbst.

Grundsatz: **Im Zweifel nicht zurückstufen, sondern klären.** Eine Rückstufung ist nur bei begründeter Überzeugung vorzunehmen; die Hürde für die Demotion liegt höher als die für „unverändert lassen". Eine zu Unrecht zurückgestufte Freigabe kostet eine erneute Prüfung, deshalb im Zweifel lieber nachfragen.

Beurteile jede Änderung unabhängig von einer vorhandenen SemVer-Stufe: Auch eine PATCH-Änderung kann inhaltlich sein. Eine Änderung der Versionsnummer ist ein Prüfanlass, jedoch nie allein eine ausreichende Grundlage für einen Statuswechsel. Rein formale Änderungen (keine Änderung an Inhalt, Bedeutung oder Prüf- und Freigabebedingungen) erfordern keine Statusaktion.

## Regeln für Freigaben

- `approved` und `done` entstehen nur durch ausdrückliche Anordnung oder bestätigten Vorschlag einer zuständigen **menschlichen** Person — bei `approved` für genau die betreffende Fassung, bei `done` für den Abschluss des Vorhabens.
- Ein maschineller Prüfbericht, ein Versionssprung, Gesprächsschweigen oder eine Selbsteinschätzung des Agenten ersetzen keine menschliche Anordnung oder Freigabe.
- Sind die für eine Datei geltenden Prüfbedingungen unbekannt, gilt die Prüfung nicht als bestanden; der Weg über einen Prüfnachweis steht dann nicht offen.
- Nimm keine selbständigen Änderungen an anderen Dateien, Prüfvorschriften oder Freigabenachweisen vor.

## Ein Überspringen ist kein Vollzug

Ein Bericht mit `result: skipped` bedeutet: **Die Datei wurde nicht geändert.** Das gilt auch dann, wenn das Hilfsskript Exitcode 0 liefert — dieser Exitcode steht für „ohne Fehler geprüft", nicht für „Status gesetzt". Ursachen sind `not_markdown`, `no_frontmatter` oder `missing_status`.

- Meldest du ein Überspringen, sage der zuständigen Person unmissverständlich, dass **nichts geschrieben wurde** und warum: zum Beispiel „Kein `status`-Feld gefunden – die Datei wurde nicht geändert."
- Behaupte niemals einen erfolgten Statuswechsel, ohne `status_changed: true` (bzw. `would_change` bei Simulation) gesehen zu haben.
- Der Skill legt nie von selbst ein `status`-Feld oder Frontmatter an. Ob das manuell geschehen soll, entscheidet allein die zuständige Person.

## Ablauf

1. Öffne die Markdown-Datei. Fehlen das oberste YAML-Frontmatter oder `status`, **überspringe** sie unverändert und melde das Überspringen nach obiger Regel.
2. Validiere den vorhandenen Status. Bei mehreren oder ungültigen Einträgen nichts überschreiben.
3. Anordnung der zuständigen Person? Führe jeden Trepplenwechsel aus und melde ihn.
4. Inhaltliche Änderung vorhanden? Bewerte Weitergeltung und Angemessenheit; stufe bei Bedarf über `reopen` auf `draft` zurück und melde dies. Bei unklarer Einstufung erst klären.
5. Sonst: bei eindeutigem Anlass einen Vorwärtsschritt vorschlagen und erst nach ausdrücklicher Zustimmung ausführen. `ready` ist alternativ aus `draft` über einen externen Prüfnachweis erreichbar.
6. Melde Datei, Anlass, alten und neuen Status, Begründung, das `evidence`-Feld (siehe unten) sowie `status_changed` und bei Simulation `would_change`. Nenne Versionswerte nur, wenn sie für die verwendete Aktion vorhanden und relevant sind.

## Mehrere Dateien

Prüfe Dateien einzeln und unabhängig. Ein Fehler bei einer Datei (Exitcode 2) bricht die übrigen nicht ab: Führe fort, sammle die Befunde und melde sie am Ende zusammen — übersprungene und fehlerhafte Dateien ausdrücklich getrennt von den tatsächlich geänderten.

## Optionales Hilfsskript

Bei verfügbarem Python 3 können mechanische Statusprüfungen und Übergänge mit [`scripts/status_lifecycle.py`](scripts/status_lifecycle.py) ausgeführt werden. Die Pfadangabe ist relativ zum **Installationsverzeichnis dieses Skills**, nicht zum Arbeitsverzeichnis des Projekts; bei einer Installation über einen Skill-Manager liegt das Skript im dortigen Skill-Ordner. Achte außerdem darauf, dass ein projekt-eigenes `scripts/status_lifecycle.py` nicht versehentlich aufgerufen wird. Unter Windows heißt der Interpreter oft `python` oder `py -3` statt `python3`.

```bash
python3 scripts/status_lifecycle.py check dokument.md
python3 scripts/status_lifecycle.py reopen dokument.md
python3 scripts/status_lifecycle.py reopen dokument.md --previous-version 0.3.1
python3 scripts/status_lifecycle.py ready dokument.md --criteria-verified --evidence "Prüfnachweis"
python3 scripts/status_lifecycle.py ready dokument.md --human-approved --evidence "Anordnung: ..."
python3 scripts/status_lifecycle.py approve dokument.md --human-approved --evidence "Anordnung: ..."
python3 scripts/status_lifecycle.py done dokument.md --human-approved --evidence "Anordnung: ..."
```

Alle Befehle benötigen nur ein vorhandenes `status`-Feld. `reopen` stuft `ready`, `approved` oder `done` auf `draft` zurück und dient der selbsttätigen Rückstufung des Agenten; das optionale `--previous-version` prüft gegen einen Versionsrücklauf in einfacher Form `MAJOR.MINOR.PATCH` ohne führende Nullen sowie ohne Prerelease- oder Build-Anhang und bezeichnet die Versionsnummer vor der Änderung. Ist der aktuelle Wert fehlend oder unlesbar, entfällt der Vergleich mit dem Vermerk `current version not comparable` im Bericht; die Rückstufung wird dennoch ausgeführt. Ein Versionsrücklauf (aktuelle Version niedriger als `--previous-version`) blockiert die Rückstufung nicht, wird aber im Bericht mit `version_regression: true` und im `reason` vermerkt — gerade ein Rollback ist ein Anlass zur Rückstufung, keine Bremse. `ready` ist aus `draft` über `--criteria-verified` mit nicht-leerem `--evidence` oder über `--human-approved` erreichbar; `approve` und `done` verlangen stets `--human-approved`. Auf Anordnung erlaubt `--human-approved` jeden bisherigen Status, einschließlich Stufensprüngen und Rückstufungen. `ready`, `approve` und `done` akzeptieren zusätzlich `--evidence`; wird es angegeben, erscheint es als Feld `evidence` im Bericht (empfohlen für jede menschliche Anordnung, siehe oben).

Fehlende Voraussetzungen führen zu einem `skipped`-Bericht auf stdout mit Exitcode 0 (`not_markdown`, `no_frontmatter`, `missing_status`). Ein ungültiger oder unlesbarer Status, ein ungültiges `--previous-version`, eine schreibgeschützte Datei oder ein fehlender Nachweis schlagen mit `Error: ...` auf stderr und Exitcode 2 fehl, ohne die Datei zu ändern. Auch der `skipped`-Bericht ändert nichts — siehe den Abschnitt „Ein Überspringen ist kein Vollzug".

Alle Befehle außer `check` akzeptieren `--expect-status` zur Prüfung des erwarteten bisherigen Status vor der Änderung; eine Abweichung schlägt mit Exitcode 2 fehl. `--dry-run` führt keine Dateiänderung aus. Das Skript ermittelt keine Änderungsarten und überprüft die übergebenen Prüf- und Freigabenachweise **nicht** inhaltlich: Der aufrufende Agent muss sie tatsächlich ermitteln und prüfen. Beim Ändern erhält das Skript die Berechtigungsbits der Datei und überschreibt schreibgeschützte Dateien nicht.
