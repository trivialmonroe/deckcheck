"""Unit conversion for benchmark and prior-analysis checks.

Currency and subscriber counts are not part of pint's default catalog, so this
module adds them. Physical units (month, year, percent) come from pint itself.
"""

from __future__ import annotations

import re

from pint import DimensionalityError, UndefinedUnitError, UnitRegistry
from pint.errors import PintError

from deckcheck.models import DeckcheckError

_REGISTRY: UnitRegistry | None = None

_WORD_ALIASES = (
    (re.compile(r"\$"), "USD"),
    (re.compile(r"\bdollars?\b", re.I), "USD"),
    (re.compile(r"\bhomes\b", re.I), "home"),
    (re.compile(r"\blines\b", re.I), "line"),
    (re.compile(r"\bsubscribers?\b", re.I), "line"),
    (re.compile(r"\bpct\b", re.I), "percent"),
    (re.compile(r"\bpercentage\b", re.I), "percent"),
    (re.compile(r"%"), "percent"),
)


class UnitError(DeckcheckError):
    """Two units cannot be compared."""


def registry() -> UnitRegistry:
    """Return the process-wide registry with deckcheck's business units."""
    global _REGISTRY
    if _REGISTRY is None:
        ureg = UnitRegistry()
        ureg.define("USD = [currency]")
        ureg.define("line = [customer]")
        ureg.define("home = [premise]")
        _REGISTRY = ureg
    return _REGISTRY


def normalize_unit(unit: str) -> str:
    """Map author-facing unit spellings onto pint units."""
    text = unit.strip()
    folded = text.casefold()
    if folded in {"fraction", "ratio", "dimensionless", "1"}:
        return "dimensionless"
    if folded in {"percent", "percentage", "pct", "%"}:
        return "percent"
    for pattern, replacement in _WORD_ALIASES:
        text = pattern.sub(replacement, text)
    return text


def convert(value: float, from_unit: str, to_unit: str) -> float:
    """Convert ``value`` from ``from_unit`` into ``to_unit``."""
    src = normalize_unit(from_unit)
    dst = normalize_unit(to_unit)
    if src == dst:
        return float(value)
    try:
        quantity = registry().Quantity(value, src)
        return float(quantity.to(dst).magnitude)
    except (UndefinedUnitError, DimensionalityError, PintError) as exc:
        raise UnitError(f"cannot convert {from_unit} to {to_unit}: {exc}") from exc
