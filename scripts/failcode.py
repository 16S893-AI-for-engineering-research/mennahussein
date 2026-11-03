"""Map GCAT FailCode (documented stage + mode codes) to a subsystem.

Codes per GCAT success definitions:
https://planet4589.org/space/gcat/web/intro/success.html
  Sn  stage failure (generic)          Sn B boom / RUD        -> Propulsion
  SnI engine did not ignite/thrust     -> Propulsion          SnP / SnPm propulsion, early shutdown -> Propulsion
  SnR failure to restart               -> Propulsion          SnU underperformance                  -> Propulsion
  SnG / SnGm guidance / attitude       -> GNC                 SnE electrical / power                -> Electrical
  SnS separation                       -> Separation          PP payload insertion propulsion       -> Propulsion
  U, UX, WX, FF, AD, blank, others     -> Unknown (not decoded by this map)
"""

from __future__ import annotations

import re

_PATTERN = re.compile(r"^(?:S\d+|PP)")  # stage prefix


def subsystem_from_failcode(code: str) -> str:
    c = (code or "").strip().rstrip("?*")
    if c.startswith("PP"):
        return "Propulsion"
    m = re.match(r"^S\d+([A-Za-z]+)?\d*$", c)
    if not m:
        # e.g. S2U? / S4P2 have suffixes; fall through to letter check below
        m2 = re.match(r"^S\d+([A-Za-z])", c)
        if not m2:
            return "Unknown"
        letter = m2.group(1)
    else:
        letter = (m.group(1) or "")[:1]
    return {
        "B": "Propulsion", "I": "Propulsion", "P": "Propulsion",
        "R": "Propulsion", "U": "Propulsion",
        "G": "GNC", "E": "Electrical", "S": "Separation",
    }.get(letter, "Unknown")
