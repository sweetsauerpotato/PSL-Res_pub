import uvicorn

# host="0.0.0.0" is IPv4-only, and that is deliberate: staff laptops reach the
# venue LAN over IPv4. The consequence is that on this machine you must verify
# with http://127.0.0.1:8000, NOT http://localhost:8000 — Windows resolves
# "localhost" to ::1 first, and clients without Happy Eyeballs (Python stdlib,
# so the smoke suite and the seed scripts) then wait out the full connect
# timeout: measured 2069 ms vs 9 ms per request. See F-28 in CODE-FINDINGS.md.
#
# Binding "::" does NOT fix this — asyncio forces IPV6_V6ONLY=1, so it would
# serve IPv6 only and cut off every LAN client. A hand-built dual-stack socket
# passed via Server.run(sockets=[...]) does work, but uvicorn then prints no
# "Uvicorn running on http://..." line, which the cold-boot runbook tells staff
# to wait for. Not worth it; use 127.0.0.1.
#
# No `workers` argument — see .claude/rules/database.md (SQLite, single writer).
if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
