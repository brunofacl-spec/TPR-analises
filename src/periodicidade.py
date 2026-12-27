"""Interpretação do campo Periodicidade (ex.: '2ª a 6ª Feira', 'Dom a 5ª feira')."""
from __future__ import annotations

from typing import Optional

# Weekday numbers: 0=Mon … 4=Fri, 5=Sat, 6=Sun
_DAY_ABBR: dict[str, int] = {
    "2a": 0, "2ª": 0, "seg": 0,
    "3a": 1, "3ª": 1, "ter": 1,
    "4a": 2, "4ª": 2, "qua": 2,
    "5a": 3, "5ª": 3, "qui": 3,
    "6a": 4, "6ª": 4, "sex": 4,
    "sab": 5, "sáb": 5, "sab.": 5,
    "dom": 6, "dom.": 6,
}


def parse_periodicidade(s: str) -> frozenset[int]:
    """Convert a Portuguese periodicidade string to a frozenset of weekday numbers.

    Unknown / empty strings return all 7 days (conservative: never filter out).
    """
    if not s or s.strip() == "":
        return frozenset(range(7))

    raw = s.strip()
    # Normalise ordinal indicators → "a", remove "feira/Feira", collapse spaces
    norm = (
        raw.lower()
        .replace("ª", "a")   # feminine ordinal U+00AA
        .replace("°", "a")   # degree sign U+00B0
        .replace("º", "a")   # masculine ordinal U+00BA  (e.g. "6º")
        .replace("feira", "")
        .replace("  ", " ")
        .strip()
    )

    def _tok_to_day(tok: str) -> Optional[int]:
        t = tok.strip().rstrip(".")
        return _DAY_ABBR.get(t)

    # Range: "X a Y"
    if " a " in norm:
        left, right = norm.split(" a ", 1)
        start = _tok_to_day(left.strip().split()[-1])
        end   = _tok_to_day(right.strip().split()[0])
        if start is not None and end is not None:
            if end >= start:
                return frozenset(range(start, end + 1))
            # Wrap-around (e.g. "Dom a 5ª" = 6,0,1,2,3)
            return frozenset(range(start, 7)) | frozenset(range(0, end + 1))

    # Enumeration: "X e Y" or "X, Y e Z"
    if " e " in norm or "," in norm:
        tokens = norm.replace(",", " ").replace(" e ", " ").split()
        days = {_tok_to_day(t) for t in tokens}
        days.discard(None)
        if days:
            return frozenset(days)

    # Single token (e.g. "Sáb", "Dom", "2ª Feira")
    tokens = norm.split()
    for tok in tokens:
        d = _tok_to_day(tok)
        if d is not None:
            return frozenset({d})

    return frozenset(range(7))  # fallback — don't filter
