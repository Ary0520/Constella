"""Stella v2 S2V-2: the second option and the what-if chips, as edits to the person's own answers (a PolicyDraft).

Owner, 21 Dec 2026: "as said" + "steadier" + chips. Attack review: the steadier option never adds an asset - each volatile share
(gold, bitcoin, Mexican and Brazilian bonds) is halved and the freed points are kept as instant dollars (the cash floor rises by
them, so the engine must hold them in dollar cash); a chip changes the answers, never a sentence; a chip that can't be built
says why.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

from src.models import PolicyDraft

VOLATILE = ("XAU", "BTC", "MXN", "BRL")
NAMES = {"XAU": "gold", "BTC": "bitcoin", "MXN": "Mexican government bonds", "BRL": "Brazilian government bonds"}
CHIP_IDS = ("without_bitcoin", "without_foreign_bonds", "more_cash", "add_gold")
STEP = 0.10


def _r(x: float) -> float:
    return round(x, 4)


def half_swings(d: PolicyDraft) -> Optional[Tuple[PolicyDraft, float]]:
    """The same mix with each volatile share halved; the freed points kept as instant dollars. None when nothing swings."""
    exp = dict(d.currency_exposure)
    freed = sum(exp[c] / 2 for c in VOLATILE if exp.get(c, 0) > 0)
    if freed <= 0:
        return None
    for c in VOLATILE:
        if exp.get(c, 0) > 0:
            exp[c] = _r(exp[c] / 2)
    exp["USD"] = _r(exp.get("USD", 0.0) + freed)
    emax = {k: _r(v / 2) if k in VOLATILE else v for k, v in d.exposure_max.items()}
    floor = _r(min(1.0, d.min_liquidity_sleeve + freed))
    return d.model_copy(update={"currency_exposure": exp, "exposure_max": emax, "min_liquidity_sleeve": floor}), _r(freed)


def _without(d: PolicyDraft, codes, excl) -> PolicyDraft:
    exp = dict(d.currency_exposure)
    freed = sum(exp.pop(c, 0.0) for c in codes)
    exp["USD"] = _r(exp.get("USD", 0.0) + freed)
    emax = {k: v for k, v in d.exposure_max.items() if k not in codes}
    return d.model_copy(update={"currency_exposure": exp, "exposure_max": emax,
                                "exclusions": list(dict.fromkeys(list(d.exclusions) + list(excl)))})


def _check(d: PolicyDraft, chip: str, known: Set[str]) -> Optional[str]:
    """Why the chip can't be built for these answers, or None."""
    exp = d.currency_exposure
    usd = exp.get("USD", 0.0)
    if chip == "without_bitcoin":
        return None if exp.get("BTC", 0) > 0 else "This basket holds no bitcoin."
    if chip == "without_foreign_bonds":
        return None if exp.get("MXN", 0) > 0 or exp.get("BRL", 0) > 0 else "This basket holds no foreign bonds."
    if chip == "more_cash":
        if d.min_liquidity_sleeve + STEP > usd + 1e-9:
            return f"Only {usd * 100:g}% is in dollars, and instant cash has to be dollars."
        return None
    if chip == "add_gold":
        if "XAU" not in known:
            return "Gold isn't available in these baskets."
        if "gold" in [e.lower() for e in d.exclusions]:
            return "You asked for no gold."
        if exp.get("XAU", 0) + STEP > d.max_single_asset_weight + 1e-9:
            return f"Gold would go above the {d.max_single_asset_weight * 100:g}% limit for one asset."
        if usd - STEP < d.min_liquidity_sleeve - 1e-9:
            return "Not enough dollars left above the instant cash you asked for."
        return None
    return "Unknown change."


def apply_chip(d: PolicyDraft, chip: str, known: Set[str]) -> PolicyDraft:
    why = _check(d, chip, known)
    if why:
        raise ValueError(why)
    if chip == "without_bitcoin":
        return _without(d, ("BTC",), ("bitcoin",))
    if chip == "without_foreign_bonds":
        return _without(d, ("MXN", "BRL"), ("cetes", "tesouro"))
    if chip == "more_cash":
        return d.model_copy(update={"min_liquidity_sleeve": _r(d.min_liquidity_sleeve + STEP)})
    exp = dict(d.currency_exposure)  # add_gold
    exp["XAU"] = _r(exp.get("XAU", 0.0) + STEP)
    exp["USD"] = _r(exp.get("USD", 0.0) - STEP)
    return d.model_copy(update={"currency_exposure": exp})


LABELS = {"without_bitcoin": "Without bitcoin", "without_foreign_bonds": "Without foreign bonds",
          "more_cash": "10 points more instant cash", "add_gold": "10 points more gold"}


def chips_for(d: PolicyDraft, known: Set[str]) -> List[Dict]:
    out = []
    for chip in CHIP_IDS:
        if chip in ("without_bitcoin", "without_foreign_bonds", "add_gold") and not (known & set(VOLATILE)):
            continue  # stack 1: only "more instant cash"
        why = _check(d, chip, known)
        out.append({"id": chip, "label": LABELS[chip], "ok": why is None, "why": why})
    return out
