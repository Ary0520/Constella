"""What the user asked for against what was built, in plain words.

The comparison is deterministic: the model may report the numbers a user said
(`asked`), but the built side and the reasons come from the engine, so a wrong
sentence from the model can never hide a difference (live 19 Dec 2026: "lend
35%" was built as 15% and nothing said so).
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Set

from src.models import AssetCandidate, OptimizationResult, PolicyDraft
from src.optimizer import MAX_LENDING_PER_POOL
from src.parser import _MAX_WORDS, _MIN_WORDS

FIELDS = ("instant", "treasuries", "lending", "euro", "gold", "bitcoin", "mexico_bonds", "brazil_bonds")
LABEL = {"instant": "ready to take out any time", "treasuries": "in US Treasuries", "lending": "lent out", "euro": "in euros",
         "gold": "in gold", "bitcoin": "in bitcoin", "mexico_bonds": "in Mexican government bonds",
         "brazil_bonds": "in Brazilian government bonds"}
# Step 20: each new field and the exposure it is built as (registry_sync's "currency").
EXPOSURE = {"gold": "XAU", "bitcoin": "BTC", "mexico_bonds": "MXN", "brazil_bonds": "BRL"}
TOLERANCE = 1.0  # percentage points: rounding to whole basis points is not a difference

_PCT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent\b|per cent\b)", re.I)
_WORDS = {
    "lending": re.compile(r"\blen[dt]\w*|\bblend\b", re.I),
    "treasuries": re.compile(r"treasur\w*|t-?bills?|government bonds?|ustry", re.I),
    "instant": re.compile(r"\bready\b|instant\w*|any (?:time|day)|take out|on hand|right away|liquid\w*", re.I),
    "euro": re.compile(r"\beuros?\b|\beurc?\b|€", re.I),
    "gold": re.compile(r"\bgold\b", re.I),
    "bitcoin": re.compile(r"\bbitcoins?\b|\bbtc\b", re.I),
    "mexico_bonds": re.compile(r"\bmexic\w*|\bcetes\b|\bpesos?\b", re.I),
    "brazil_bonds": re.compile(r"\bbrazil\w*|\btesouro\b|\bselic\b|\breais\b", re.I),
}
_CAP = re.compile(r"\bper (?:asset|issuer|company)\b|\bsingle asset\b|\bone (?:asset|company)\b|\bunder\b|\bbelow\b|\bless than\b", re.I)
_CLAUSE = re.compile(r"[,;\n]|\.(?!\d)|\band\b|\bbut\b|\bthen\b", re.I)


def clean_asked(raw: Any) -> Dict[str, float]:
    """Keep only known fields with a real percentage; anything else is dropped."""
    if isinstance(raw, list):
        items = [(i.get("field"), i.get("pct")) for i in raw if isinstance(i, dict)]
    elif isinstance(raw, dict):
        items = list(raw.items())
    else:
        return {}
    out: Dict[str, float] = {}
    for field, pct in items[:20]:
        if field not in FIELDS or isinstance(pct, bool) or not isinstance(pct, (int, float)):
            continue
        if math.isfinite(pct) and 0 <= pct <= 100:
            out[field] = float(pct)  # the latest wins
    return out


def asked_from_text(text: str) -> Dict[str, float]:
    """Percentages the text itself ties to one thing, clause by clause. Used when the AI is unavailable."""
    out: Dict[str, float] = {}
    for clause in _CLAUSE.split(text or ""):
        nums = _PCT.findall(clause)
        kinds = [k for k, rx in _WORDS.items() if rx.search(clause)]
        if "mexico_bonds" in kinds or "brazil_bonds" in kinds:
            kinds = [k for k in kinds if k != "treasuries"]  # "Mexican government bonds" are not US Treasuries
        if len(nums) != 1 or len(kinds) != 1 or not 0 <= float(nums[0]) <= 100:
            continue
        low = clause.lower()
        # "No more than 25% in euros" is a limit, not a request. "At least 30% ready" is how people ask for instant cash.
        if _CAP.search(low) or _MAX_WORDS.search(low) or (_MIN_WORDS.search(low) and kinds[0] != "instant"):
            continue
        out[kinds[0]] = float(nums[0])
    return out


def _built(opt: OptimizationResult) -> Dict[str, float]:
    return {
        "instant": opt.sleeve_weights.get("cash", 0.0) * 100,
        "treasuries": opt.sleeve_weights.get("usd_gov_fund", 0.0) * 100,
        "lending": opt.sleeve_weights.get("lending", 0.0) * 100,
        "euro": opt.currency_weights.get("EUR", 0.0) * 100,
        **{f: opt.currency_weights.get(code, 0.0) * 100 for f, code in EXPOSURE.items()},
    }


def _why(field: str, asked: float, got: float, policy: PolicyDraft, candidates: List[AssetCandidate],
         available: Optional[Set[str]] = None) -> str:
    lend_cap, cap = MAX_LENDING_PER_POOL * 100, policy.max_single_asset_weight * 100
    if field == "lending" and asked > got:
        if asked > lend_cap:
            return (f"Lending is limited to {lend_cap:g}% of a basket: getting that money back can take a day, "
                    "and a lending market can take losses.")
        if "lending" in policy.exclusions:
            return "This basket has no lending, as you asked."
    if field == "bitcoin" and asked > got and got >= 15 - TOLERANCE:
        return "Bitcoin is limited to 15% of a basket: it can lose half its value in a year, and this keeps that to a small part."
    if field in ("treasuries", "euro", *EXPOSURE) and asked > cap and got >= cap - TOLERANCE:
        return (f"No single asset goes above {cap:g}% of this basket. To allow more, say "
                f"\"up to {asked:g}% per asset and {asked:g}% per company\".")
    if field in ("mexico_bonds", "brazil_bonds", "treasuries") and asked > got:
        iss = policy.max_issuer_weight * 100
        if sum(1 for c in candidates if c.issuer == "ETHERFUSE") > 1:
            return (f"Etherfuse issues the US, Mexican and Brazilian bond tokens, so together they count toward one "
                    f"{iss:g}% limit per company.")
    if field in EXPOSURE and got <= TOLERANCE:
        if EXPOSURE[field] in (available or {c.currency.upper() for c in candidates}):
            # Review 2: it was left out only because no share was given ("some gold"), not because it can't be held.
            return f"It is left out until you give it a share as a percent, for example \"10% {LABEL[field]}\"."
        return "That asset isn't available to you in this basket."
    return "You set limits, not exact shares: the engine picks the mix inside them."


def plain_differences(asked: Dict[str, float], policy: PolicyDraft, opt: OptimizationResult,
                      candidates: List[AssetCandidate], available: Optional[Set[str]] = None) -> List[Dict[str, str]]:
    """`available`: the exposures this person is eligible for before the currency filter (step 20), so an asset left out only
    for want of a share is told how to add it."""
    built, out = _built(opt), []
    for field in FIELDS:
        if field not in asked:
            continue
        want, got = asked[field], built[field]
        gap = want - got
        # More instant cash than asked for is a floor doing its job, not a difference.
        if abs(gap) <= TOLERANCE or (field == "instant" and gap < 0):
            continue
        out.append({"what": field, "asked": f"{want:g}% {LABEL[field]}", "got": f"{round(got, 1):g}%",
                    "why": _why(field, want, got, policy, candidates, available)})
    return out
