# Deploy-Smoke-Test

Nach **jedem** Deploy auf dem Venue-Laptop ausfuehren, bevor die Halle oeffnet.

## Ausfuehren

1. `start.bat` muss laufen (das schwarze Fenster ist offen).
2. `smoke\PSL-Smoke-Test.bat` doppelklicken.
3. Ergebniszeile unten lesen.

Dauer: unter einer Sekunde.

## Ergebnis

| Anzeige | Bedeutung | Was tun |
|---|---|---|
| **ALLES OK** | Alle Pruefungen bestanden | Deploy freigeben |
| **OK MIT HINWEISEN** | Nichts kaputt, aber etwas ist erwaehnenswert | Hinweise lesen, dann freigeben |
| **FEHLER** | Etwas Wichtiges funktioniert nicht | **Deploy nicht freigeben**, zurueckrollen (IMPLEMENTATION.md 5.3) |

Rueckgabewerte fuer Skripte: `0` = ok, `2` = Hinweise, `1` = Fehler.

## Was geprueft wird

**Blockierend (Deploy stoppen):**

1. **Backend erreichbar und gesund** — `/api/health`, SQLite und `state.json` lesbar.
2. **Ausgelieferter Frontend-Build** — die Startseite kommt, alle referenzierten
   JS/CSS-Dateien liefern 200, und das ausgelieferte `index.html` stimmt mit
   `backend/static/index.html` auf der Platte ueberein. Faengt genau den Fehler ab,
   der schon einmal passiert ist: `backend/static/` war 6 Tage alt und haette drei
   Phasen an Korrekturen still zurueckgenommen. Ein unvollstaendiges `static/`
   ergibt einen weissen Bildschirm bei voellig gesundem Backend.
3. **Kernablauf** — Reservierung anlegen, zurueckelesen, im Kalender finden,
   wieder loeschen; danach einen Tisch belegen und freigeben.
4. **Live-Verbindung (WebSocket)** — ohne sie frieren alle Laptops auf altem Stand
   ein, waehrend das Backend voellig gesund aussieht.

**Nur Hinweis:**

5. Tagesstand von `state.json` (steht er auf heute?).
6. Alter der neuesten Sicherung.
7. Antwortzeiten.

## Sicherheit — was der Test NICHT tut

- **Er drueckt niemals „Neuer Tag".** Das wuerde die laufende Schicht loeschen:
  alle Zuordnungen, Sitzungen und Timer waeren weg.
- **Er fasst keinen echten Tisch an.** Zum Belegen/Freigeben nutzt er die erfundene
  Tisch-ID `SMOKE-TEST-TISCH`, die auf keinem Stockwerk existiert und im Hallenplan
  nicht auftaucht. Zusaetzlich vergleicht er die Tischliste vorher/nachher und
  meldet einen Fehler, falls sich sonst etwas geaendert hat.
- **Er raeumt auf.** Die Test-Reservierung (Kunde `ZZ-SMOKETEST-BITTE-IGNORIEREN`,
  Datum ~400 Tage in der Zukunft) wird sofort geloescht. Klappt das nicht, steht am
  Ende unter „Von Hand aufzuraeumen", was noch zu entfernen ist.
- Er schreibt keine Dateien und braucht keine Entwickler-Werkzeuge.

## Voraussetzungen

Nur die Python-Standardbibliothek — laeuft mit dem `backend\venv`, das ohnehin auf
dem Venue-Rechner liegt. Kein `pytest`, kein `httpx`, kein `npm`.

PINs werden aus `backend\.env` gelesen (oder aus den Umgebungsvariablen
`STAFF_PIN` / `ADMIN_PIN`). Ohne `ADMIN_PIN` laeuft alles durch, nur die
Test-Reservierung muss dann von Hand geloescht werden.

## Anderer Rechner oder Port

```
set PSL_SMOKE_URL=http://192.168.1.50:8000
python smoke\psl_smoke.py
```

**`127.0.0.1` statt `localhost` verwenden.** Auf Windows loest `localhost` zuerst
nach IPv6 (`::1`) auf; uvicorn lauscht nur auf IPv4 (`0.0.0.0`), also laeuft jede
Anfrage erst in einen Timeout. Gemessen: **2057 ms statt 20 ms pro Anfrage** — der
Test dauerte damit 31 s statt 0,3 s. Siehe CODE-FINDINGS.md F-28.

## Abgrenzung

Dies ist die Deploy-Stufe. Die Entwickler-Testsuite (`backend/tests/`,
`frontend/src/**/*.test.ts`, 447 Tests) laeuft gegen den Code auf der
Entwicklermaschine und **darf niemals auf dem Venue-Rechner ausgefuehrt werden** —
sie wuerde in Sandbox-Pfade schreiben, aber die Trennung ist bewusst hart
(`backend/tests/conftest.py`). Siehe TEST-PLAN.md „Tier boundary rules".
