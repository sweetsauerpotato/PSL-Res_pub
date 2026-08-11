"""
Shared business constants.

Single source of truth for values that were previously duplicated across
routes/reservations.py and services/availability.py (QA Phase 3, 2026-08-09) —
duplication is how CAPACITY drifted from the table layout in Phase 2.
"""

# Canonical spielart names — the only values ever stored in reservations.art.
VALID_SPIELARTEN = {"Pool", "Snooker", "Darts", "Tischtennis", "Kicker", "Gastro"}

# Aliases normalized to the canonical name on input (case-insensitive lookup key).
SPIELART_ALIAS: dict[str, str] = {
    "billard": "Pool",
    "billiard": "Pool",
    "dart": "Darts",
    "tt": "Tischtennis",
    "tischtennis": "Tischtennis",
}
