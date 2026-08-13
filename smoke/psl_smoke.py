#!/usr/bin/env python3
"""
PSL Deploy-Smoke-Test — laeuft NACH jedem Deploy auf dem Venue-Laptop.

TEST-PLAN.md Phase 10. Bewusst getrennt von der Entwickler-Testsuite:

  * NUR Python-Standardbibliothek. Der Venue-venv hat kein pytest und kein httpx
    (siehe backend/requirements.txt), also darf hier nichts importiert werden,
    was dort fehlt.
  * NUR HTTP gegen den laufenden Server. Keine Fixtures, kein Datenbankzugriff,
    kein Schreiben in Dateien.
  * Laufzeit unter ~30 Sekunden. Jemand wartet darauf, die Halle zu oeffnen.
  * Raeumt alles wieder auf, was es anlegt.
  * Ruft NIEMALS POST /api/neuer-tag auf. Das wuerde die laufende Schicht
    loeschen. Der Kernablauf nutzt stattdessen eine erfundene Tisch-ID, die auf
    keinem Stockwerk existiert, damit kein echter Tisch beruehrt wird.

Rueckgabewerte:  0 = alles ok  ·  1 = Deploy stoppen  ·  2 = nur Warnungen
"""
from __future__ import annotations

import base64
import json
import os
import re
import socket
import ssl  # noqa: F401  (import guard: some minimal builds lack it; fail early)
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

# 127.0.0.1, NICHT localhost: uvicorn bindet 0.0.0.0 (nur IPv4). Windows loest
# "localhost" zuerst nach ::1 auf, wartet auf den Timeout und faellt erst dann auf
# IPv4 zurueck — gemessen 2057 ms statt 20 ms pro Anfrage. Siehe F-28.
BASE = os.environ.get("PSL_SMOKE_URL", "http://127.0.0.1:8000").rstrip("/")
REPO = Path(__file__).resolve().parent.parent
STATIC_DIR = REPO / "backend" / "static"
VERSION_FILE = REPO / "backend" / "VERSION"
DATA_DIR = REPO / "data"
BACKUP_DIR = Path(os.environ.get("GOOGLE_DRIVE_BACKUP_PATH", str(DATA_DIR / "backups")))

# Erfundene Tisch-ID: existiert in keiner Etage, taucht im Hallenplan nicht auf.
SMOKE_TABLE = "SMOKE-TEST-TISCH"
SMOKE_GUEST = "ZZ-SMOKETEST-BITTE-IGNORIEREN"

TIMEOUT = 10
LATENCY_BUDGET_MS = 1500     # Warnung, kein Abbruch
BACKUP_MAX_AGE_H = 2

blocking_failures: list[str] = []
warnings: list[str] = []
cleanup_notes: list[str] = []


# ── Ausgabe ──────────────────────────────────────────────────────────────────

def ok(msg: str) -> None:
    print(f"  [OK]      {msg}")


def fail(check: str, msg: str) -> None:
    blocking_failures.append(f"{check}: {msg}")
    print(f"  [FEHLER]  {msg}")


def warn(check: str, msg: str) -> None:
    warnings.append(f"{check}: {msg}")
    print(f"  [WARNUNG] {msg}")


def head(n: int, title: str) -> None:
    print(f"\n{n}. {title}")


# ── HTTP (nur stdlib) ────────────────────────────────────────────────────────

def request(method: str, path: str, body=None, pin: str | None = None, timeout=TIMEOUT):
    """Gibt (status, bytes, elapsed_ms) zurueck. Wirft nur bei Netzwerkfehlern."""
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if pin:
        req.add_header("X-PIN", pin)
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = resp.read()
            return resp.status, payload, (time.perf_counter() - started) * 1000
    except urllib.error.HTTPError as e:
        return e.code, e.read(), (time.perf_counter() - started) * 1000


def get_json(path: str, pin: str | None = None):
    status, payload, ms = request("GET", path, pin=pin)
    try:
        return status, json.loads(payload.decode("utf-8")), ms
    except Exception:
        return status, None, ms


def read_pins() -> tuple[str | None, str | None]:
    staff = os.environ.get("STAFF_PIN")
    admin = os.environ.get("ADMIN_PIN")
    env_file = REPO / "backend" / ".env"
    if (not staff or not admin) and env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            value = value.strip().strip('"').strip("'")
            if key.strip() == "STAFF_PIN" and not staff:
                staff = value
            elif key.strip() == "ADMIN_PIN" and not admin:
                admin = value
    return staff, admin


# ── 1. Health (BLOCKIEREND) ──────────────────────────────────────────────────

def check_health() -> dict | None:
    head(1, "Backend erreichbar und gesund")
    try:
        status, body, ms = get_json("/api/health")
    except Exception as e:
        fail("health", f"Backend antwortet nicht auf {BASE} ({e.__class__.__name__}). "
                       "Laeuft start.bat? Ist das schwarze Fenster offen?")
        return None

    if status != 200 or not isinstance(body, dict):
        fail("health", f"/api/health antwortet mit HTTP {status} statt 200: {body}")
        return None
    for key in ("sqlite", "state_json"):
        if body.get(key) != "ok":
            fail("health", f"/api/health meldet {key} = {body.get(key)!r}")
            return None
    ok(f"/api/health in Ordnung ({ms:.0f} ms), Version: {body.get('version', '?')}")
    return body


# ── 2. Ausgelieferter Build (BLOCKIEREND) ────────────────────────────────────

def check_served_build(health: dict) -> None:
    head(2, "Ausgelieferter Frontend-Build passt zum Deploy")
    try:
        status, payload, _ = request("GET", "/")
    except Exception as e:
        fail("build", f"Startseite nicht erreichbar ({e.__class__.__name__})")
        return
    if status != 200:
        fail("build", f"Startseite antwortet mit HTTP {status}. "
                      "Wurde backend/static/ nach dem Build kopiert?")
        return

    html = payload.decode("utf-8", errors="replace")
    assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', html)
    if not assets:
        fail("build", "index.html verweist auf keine /assets/-Dateien — "
                      "backend/static/ ist vermutlich unvollstaendig")
        return

    broken = []
    for asset in sorted(set(assets)):
        try:
            a_status, a_payload, _ = request("GET", asset)
        except Exception:
            broken.append(asset)
            continue
        if a_status != 200 or not a_payload:
            broken.append(f"{asset} (HTTP {a_status})")
    if broken:
        fail("build", "Diese Dateien fehlen im ausgelieferten Build "
                      f"(weisser Bildschirm auf den Laptops): {', '.join(broken)}")
        return
    ok(f"index.html und {len(set(assets))} Asset-Datei(en) werden ausgeliefert")

    # Auf der Platte vs. ausgeliefert: erkennt eine halbe/veraltete Kopie.
    disk_index = STATIC_DIR / "index.html"
    if disk_index.exists():
        if disk_index.read_bytes().strip() != payload.strip():
            fail("build", "Ausgeliefertes index.html unterscheidet sich von "
                          "backend/static/index.html — Server laeuft mit altem Build, "
                          "bitte neu starten")
        else:
            ok("Ausgeliefertes index.html entspricht backend/static/ auf der Platte")
    else:
        warn("build", "backend/static/index.html nicht gefunden — Pruefung "
                      "gegen die Platte uebersprungen")

    version = health.get("version", "dev")
    if VERSION_FILE.exists():
        expected = VERSION_FILE.read_text(encoding="utf-8").strip()
        if version != expected:
            fail("build", f"/api/health meldet Version {version!r}, "
                          f"backend/VERSION enthaelt {expected!r} — "
                          "der Server laeuft mit einem anderen Stand als deployt wurde")
        else:
            ok(f"Version stimmt ueberein: {version}")
    elif version == "dev":
        warn("build", "Keine backend/VERSION vorhanden, /api/health meldet 'dev'. "
                      "Auf dem Venue-Rechner sollte hier ein Deploy-Tag stehen.")


# ── 3. Kernablauf (BLOCKIEREND) ──────────────────────────────────────────────

def check_core_flow(staff_pin: str | None, admin_pin: str | None) -> None:
    head(3, "Kernablauf: Reservierung anlegen, Tisch belegen, freigeben")
    if not staff_pin:
        fail("ablauf", "Keine STAFF_PIN gefunden (backend/.env oder Umgebungsvariable)")
        return

    # 3a — SQLite: anlegen, lesen, loeschen.
    future = (datetime.now() + timedelta(days=400)).strftime("%Y-%m-%d")
    payload = {
        "datum": future, "startzeit": "18:00", "endzeit": "20:00",
        "kunde": SMOKE_GUEST, "art": "Pool", "personen": "2", "standort": "EG",
        "bemerkung": "Automatischer Deploy-Test, wird sofort geloescht",
    }
    status, body, _ = request("POST", "/api/reservations", payload, pin=staff_pin)
    if status != 201:
        fail("ablauf", f"Reservierung anlegen fehlgeschlagen (HTTP {status}): "
                       f"{body[:200].decode('utf-8', 'replace')}")
        return
    res_id = json.loads(body)["id"]
    ok("Reservierung angelegt (Datenbank schreibt)")

    try:
        status, read_back, _ = get_json(f"/api/reservations/{res_id}")
        if status != 200 or read_back.get("kunde") != SMOKE_GUEST:
            fail("ablauf", "Angelegte Reservierung konnte nicht zurueckgelesen werden")
        else:
            ok("Reservierung wieder auslesbar (Datenbank liest)")

        status, month, _ = get_json(f"/api/reservations?month={future[:7]}")
        if status != 200 or not any(r["id"] == res_id for r in month.get("reservations", [])):
            fail("ablauf", "Reservierung fehlt in der Monatsliste (Kalender)")
        else:
            ok("Reservierung erscheint im Kalender")
    finally:
        if admin_pin:
            d_status, _, _ = request("DELETE", f"/api/reservations/{res_id}", pin=admin_pin)
            if d_status == 200:
                ok("Test-Reservierung wieder geloescht")
            else:
                cleanup_notes.append(
                    f"Test-Reservierung {res_id} ({SMOKE_GUEST}) konnte nicht geloescht "
                    f"werden (HTTP {d_status}) — bitte im Kalender am {future} entfernen")
                warn("ablauf", cleanup_notes[-1])
        else:
            cleanup_notes.append(
                f"Keine ADMIN_PIN: Test-Reservierung {res_id} ({SMOKE_GUEST}) am "
                f"{future} bitte von Hand loeschen")
            warn("ablauf", cleanup_notes[-1])

    # 3b — state.json: belegen/freigeben auf einer erfundenen Tisch-ID.
    before_status, before_state, _ = get_json("/api/state")
    if before_status != 200 or not isinstance(before_state, dict):
        fail("ablauf", f"/api/state nicht lesbar (HTTP {before_status})")
        return
    sessions_before = set(before_state.get("table_sessions", {}))

    status, _, _ = request("POST", f"/api/walk-in/{SMOKE_TABLE}", pin=staff_pin)
    if status != 200:
        fail("ablauf", f"Tisch belegen fehlgeschlagen (HTTP {status})")
        return
    _, mid_state, _ = get_json("/api/state")
    if SMOKE_TABLE not in mid_state.get("table_sessions", {}):
        fail("ablauf", "Belegung wurde nicht in state.json geschrieben")
    else:
        ok("Tisch belegt (state.json schreibt)")

    status, _, _ = request("PUT", f"/api/tables/{SMOKE_TABLE}/status",
                           {"status": "frei"}, pin=staff_pin)
    if status != 200:
        cleanup_notes.append(f"Test-Sitzung auf {SMOKE_TABLE} konnte nicht freigegeben werden")
        fail("ablauf", f"Tisch freigeben fehlgeschlagen (HTTP {status})")
        return

    _, after_state, _ = get_json("/api/state")
    sessions_after = set(after_state.get("table_sessions", {}))
    if SMOKE_TABLE in sessions_after:
        cleanup_notes.append(f"Test-Sitzung auf {SMOKE_TABLE} ist noch offen")
        fail("ablauf", "Tisch konnte nicht freigegeben werden")
    elif sessions_after != sessions_before:
        fail("ablauf", "Der Test hat andere Tische veraendert — bitte Hallenplan pruefen: "
                       f"{sessions_after.symmetric_difference(sessions_before)}")
    else:
        ok("Tisch freigegeben, Hallenplan wieder wie vorher")


# ── 4. WebSocket (BLOCKIEREND) ───────────────────────────────────────────────

def check_websocket() -> None:
    head(4, "Live-Verbindung (WebSocket) zu den Laptops")
    host = BASE.split("://", 1)[-1]
    hostname, _, port_s = host.partition(":")
    port = int(port_s or 80)

    key = base64.b64encode(os.urandom(16)).decode()
    handshake = (
        f"GET /ws HTTP/1.1\r\nHost: {hostname}:{port}\r\n"
        f"Upgrade: websocket\r\nConnection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
    ).encode()

    sock = None
    try:
        sock = socket.create_connection((hostname, port), timeout=TIMEOUT)
        sock.settimeout(TIMEOUT)
        sock.sendall(handshake)

        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                break
            buf += chunk
        if b"101" not in buf.split(b"\r\n", 1)[0]:
            fail("websocket", "Server verweigert die Live-Verbindung. Backend antwortet zwar "
                              "auf HTTP, aber die Laptops wuerden auf altem Stand einfrieren.")
            return

        # Alles nach dem Handshake gehoert schon zum ersten Frame.
        pending = bytearray(buf.split(b"\r\n\r\n", 1)[1])

        def recv_exact(n: int) -> bytes:
            while len(pending) < n:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                pending.extend(chunk)
            out = bytes(pending[:n])
            del pending[:n]
            return out

        header = recv_exact(2)
        if len(header) < 2:
            fail("websocket", "Keine Startnachricht vom Server erhalten")
            return
        length = header[1] & 0x7F
        if length == 126:
            length = int.from_bytes(recv_exact(2), "big")
        elif length == 127:
            length = int.from_bytes(recv_exact(8), "big")
        body = recv_exact(length)

        msg = json.loads(body.decode("utf-8", errors="replace"))
        if msg.get("type") != "state_update" or "payload" not in msg:
            fail("websocket", f"Unerwartete Startnachricht: {str(msg)[:120]}")
            return
        n_tables = len(msg["payload"].get("table_sessions", {}))
        ok(f"Live-Verbindung steht, Startdaten empfangen ({n_tables} belegte Tische)")
    except Exception as e:
        fail("websocket", f"Live-Verbindung fehlgeschlagen ({e.__class__.__name__}: {e}). "
                          "Die Laptops wuerden keine Aktualisierungen mehr bekommen.")
    finally:
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass


# ── 5.-8. Warnungen ──────────────────────────────────────────────────────────

def check_state_date() -> None:
    head(5, "Tagesstand von state.json")
    status, state, _ = get_json("/api/state")
    if status != 200 or not isinstance(state, dict):
        warn("tagesstand", f"/api/state nicht lesbar (HTTP {status})")
        return
    try:
        import pytz
        heute = datetime.now(pytz.timezone("Europe/Berlin")).strftime("%Y-%m-%d")
    except Exception:
        heute = datetime.now().strftime("%Y-%m-%d")

    if state.get("date") != heute:
        warn("tagesstand", f"state.json steht auf {state.get('date')}, heute ist {heute}. "
                           "Normal vor dem Schichtstart — 'Neuer Tag' wurde heute noch nicht "
                           "gedrueckt. (Dieser Test drueckt ihn absichtlich NICHT.)")
    else:
        ok(f"state.json steht auf heute ({heute})")


def check_backup_freshness() -> None:
    head(6, "Aktuelle Sicherung vorhanden")
    if not BACKUP_DIR.exists():
        warn("sicherung", f"Sicherungsordner nicht gefunden: {BACKUP_DIR}")
        return
    files = [p for p in BACKUP_DIR.rglob("*") if p.is_file()]
    if not files:
        warn("sicherung", f"Keine Sicherungsdateien in {BACKUP_DIR}")
        return
    newest = max(files, key=lambda p: p.stat().st_mtime)
    age_h = (time.time() - newest.stat().st_mtime) / 3600
    if age_h > BACKUP_MAX_AGE_H:
        warn("sicherung", f"Neueste Sicherung ist {age_h:.1f} h alt ({newest.name}). "
                          "Nach einem Neustart dauert es bis zu 1 h bis zur ersten Sicherung.")
    else:
        ok(f"Neueste Sicherung {age_h:.1f} h alt ({newest.name})")


def check_latency() -> None:
    head(7, "Antwortzeiten")
    _, _, state_ms = get_json("/api/state")
    month = datetime.now().strftime("%Y-%m")
    _, _, month_ms = get_json(f"/api/reservations?month={month}")
    for label, ms in (("Hallenplan (/api/state)", state_ms), ("Kalendermonat", month_ms)):
        if ms > LATENCY_BUDGET_MS:
            warn("antwortzeit", f"{label}: {ms:.0f} ms (Richtwert {LATENCY_BUDGET_MS} ms)")
        else:
            ok(f"{label}: {ms:.0f} ms")
    print("     Hinweis: von einem Staff-Laptop im WLAN messen, nicht nur hier.")


def main() -> int:
    print("=" * 72)
    print("  PSL Deploy-Smoke-Test")
    print(f"  Ziel: {BASE}")
    print(f"  Zeit: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}")
    print("=" * 72)

    staff_pin, admin_pin = read_pins()
    started = time.perf_counter()

    health = check_health()
    if health is None:
        print_summary(time.perf_counter() - started)
        return 1

    check_served_build(health)
    check_core_flow(staff_pin, admin_pin)
    check_websocket()
    check_state_date()
    check_backup_freshness()
    check_latency()

    return print_summary(time.perf_counter() - started)


def print_summary(elapsed: float) -> int:
    print("\n" + "=" * 72)
    if blocking_failures:
        print("  ERGEBNIS: FEHLER — DEPLOY NICHT FREIGEBEN")
        print("=" * 72)
        for item in blocking_failures:
            print(f"  * {item}")
        print("\n  Naechster Schritt: auf den vorherigen Stand zurueck.")
        print("    git reset --hard <vorheriger deploy-Tag>   und Backend neu starten")
        print("    (siehe IMPLEMENTATION.md 5.3 Rollback)")
        code = 1
    elif warnings:
        print("  ERGEBNIS: OK MIT HINWEISEN — Deploy kann freigegeben werden")
        code = 2
    else:
        print("  ERGEBNIS: ALLES OK")
        code = 0

    if warnings:
        print("\n  Hinweise:")
        for item in warnings:
            print(f"  * {item}")
    if cleanup_notes:
        print("\n  Von Hand aufzuraeumen:")
        for item in cleanup_notes:
            print(f"  * {item}")

    print(f"\n  Dauer: {elapsed:.1f} s")
    print("=" * 72)
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nAbgebrochen.")
        sys.exit(1)
