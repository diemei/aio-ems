# Utility helpers for AIO-EMS component

from typing import Final

__all__: Final = ["validate_hhmm"]

def validate_hhmm(tod: str) -> bool:
    """Return True if *tod* is a zero-padded HH:MM string within 24-hour range."""
    if len(tod) != 5 or tod[2] != ":":
        return False
    hh, mm = tod.split(":", 1)
    if not (hh.isdigit() and mm.isdigit()):
        return False
    hour = int(hh)
    minute = int(mm)
    return 0 <= hour < 24 and 0 <= minute < 60