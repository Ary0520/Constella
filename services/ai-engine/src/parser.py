"""
Parser module for the Constella AI Thesis Engine.
Converts plain-English investment statements into typed, validated PolicyDraft schemas.
Enforces closed universe awareness and conservative defaults for ambiguous inputs.
"""

import re
from typing import Dict, List, Optional, Set
from src.models import PolicyDraft


# Known unregistered tickers and cryptos outside the closed Stellar asset registry
UNREGISTERED_SYMBOLS = {
    "TSLA", "TESLA", "BTC", "BITCOIN", "ETH", "ETHEREUM",
    "SOL", "SOLANA", "AAPL", "APPLE", "AMZN", "AMAZON",
    "GOOG", "GOOGLE", "NVDA", "NVIDIA", "MSFT", "MICROSOFT"
}


# REGISTRY.md "Issuer Concentration Policy": defaults, user-configurable.
DEFAULT_MAX_ISSUER = 0.30
DEFAULT_MAX_SINGLE_ASSET = 0.25

# Clauses: split on , ; " and " " but " and on a period that ends a sentence
# (not the one inside "22.5%").
# Step 20: never the comma inside a number ("$5,000", "12,5%").
_CLAUSE_SPLIT = re.compile(r";|,(?!\d)|\.(?=\s|$)|\band\b|\bbut\b", re.IGNORECASE)
_PCT = re.compile(r"(\d+(?:\.\d+)?)\s*%")
# Step 20, stack 2 only (stack 1 reads numbers as before): "12,5%", "20 percent", "20 per cent".
_PCT_WIDE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:%|percent\b|per cent\b)", re.I)
# Step 4: fraction words read as percentages ("hold a third in euro" is the
# founding doc's own example). Word boundaries keep "behalf" etc. intact.
_FRACTIONS = [
    (re.compile(r"\btwo[\s-]+thirds\b", re.I), "66.67%"),
    (re.compile(r"\bthree[\s-]+quarters\b", re.I), "75%"),
    (re.compile(r"\b(?:a|one)[\s-]+third\b", re.I), "33.33%"),
    (re.compile(r"\b(?:a|one)[\s-]+quarter\b", re.I), "25%"),
    (re.compile(r"\b(?:a|one)?[\s-]*half\b", re.I), "50%"),
]


def _fractions_as_percent(text: str) -> str:
    for rx, pct in _FRACTIONS:
        text = rx.sub(pct, text)
    return text
_MAX_WORDS = re.compile(r"no more than|not more than|at most|\bmax(?:imum)?\b|\bup to\b|\bcap(?:ped)?\b|\blimit(?:ed)?\b|\babove\b|\bover\b|\bceiling\b|<=|≤"
                        r"|\bnever\b.{0,40}?\bmore than\b|\btops\b")
_MIN_WORDS = re.compile(r"at least|\bminimum\b|\bmin\b|no less than|not less than")
_ISSUER = re.compile(r"\bissuers?\b|\bper\s+company\b")
# "any one company" is ordinary speech, so it is a limit only next to a limit word ("at most 20% with any one company").
_COMPANY = re.compile(r"\b(?:single|any|each|one)\s+(?:one\s+|single\s+)?compan(?:y|ies)\b")
_EURO = re.compile(r"\b(?:eur|euros?|eurc|european)\b|€", re.I)  # step 20: "Europe" is not euros; "European bonds" still are
_NO_EURO = re.compile(r"\b(?:no|not any|without(?: any)?|zero|exclud\w*|avoid\w*|skip|never)\s+(?:any\s+)?(?:eur\w*|€)", re.I)


def wants_euros(text: str) -> bool:
    """Euros are mentioned, and not only to refuse them."""
    return bool(_EURO.search(_NO_EURO.sub(" ", text or "")))
_ASSET = re.compile(r"\b(?:single|any|each|one|per)\s+(?:single\s+)?(?:assets?|tokens?|holdings?|positions?)\b")
# Step 20: stack 2's exposures (registry_sync: the asset's "currency"). Each: code, plain name, words, the exclusion it maps to.
# Review 2 (21 Dec): bond words need bond context ("a Mexican freelancer", "paid in reais" are not bonds).
_BOND = r"(?:government\s+|gov\s+|federal\s+)?(?:bonds?|bills?|debt|treasur\w*|securities)"
EXPOSURES = [
    ("XAU", "gold", r"\bgold\b", "gold"),
    ("BTC", "bitcoin", r"\b(?:bitcoins?|btc)\b", "bitcoin"),
    ("MXN", "Mexican government bonds", r"\b(?:cetes|mexic\w*\s+" + _BOND + r")\b", "cetes"),
    ("BRL", "Brazilian government bonds", r"\b(?:tesouro(?:\s+selic)?|selic|brazil\w*\s+" + _BOND + r")\b", "tesouro"),
]
_EXPOSURE_RX = {code: re.compile(rx, re.I) for code, _, rx, _ in EXPOSURES}
# Saying no is read loosely: keeping an asset out is always safe ("nothing Brazilian", "no crypto" is handled elsewhere).
_EXCLUDE_WORDS = {"XAU": r"gold", "BTC": r"(?:bitcoins?|btc)", "MXN": r"(?:mexic\w*|cetes|pesos?)",
                  "BRL": r"(?:brazil\w*|tesouro|selic|reais)"}
_NEGATED = (r"\b(?:no|not any|without(?: any)?|zero|exclud\w*|avoid\w*|skip|never|nothing|except|instead of|other than|"
            r"rather than|but not)\s+(?:any\s+)?(?:\w+\s+)?")
# A number belongs to an asset only when the sentence ties them: "20% in gold", "20% of my dollars into gold", "20% of $5,000 into
# bitcoin" (only small linking words between), or "Bitcoin: 10%". Review 2: "keep 25% instant cash" next to "reais", "20% in anything
# except bitcoin", "keep 20% on hand because bitcoin scares me" all gave the number to the asset.
_LINK = r"(?:in|into|to|of|for|on|as|towards?)"
_FILLER = r"(?:my|our|the|a|an|this|that|it|all|savings|money|funds?|portfolio|basket|dollars?|usdc?|\$[\d,.]+k?|test|real|some|physical)"
_TIE_AFTER = {code: re.compile(rf"^\s*(?:{_LINK}\s+)?(?:{_FILLER}\s+){{0,3}}?(?:{_LINK}\s+)?(?:{_FILLER}\s+){{0,2}}?{rx}", re.I)
              for code, _, rx, _ in EXPOSURES}
_TIE_BEFORE = {code: re.compile(rf"{rx}\s*(?::|=|-|at|about|around)?\s*$", re.I) for code, _, rx, _ in EXPOSURES}
_ANY_EXPOSURE = "(?:" + "|".join(rx for _, _, rx, _ in EXPOSURES) + ")"
# One number for two assets ("half in gold and bitcoin"): asked about, never split by guess. The first asset must be tied to the
# number, and the second not refused ("20% gold and no bitcoin" is one share).
_JOINED = re.compile(rf"(\d+(?:[.,]\d+)?)\s*(?:%|percent\b|per cent\b)\s*(?:{_LINK}\s+)?(?:{_FILLER}\s+){{0,3}}?(?:{_LINK}\s+)?"
                     rf"{_ANY_EXPOSURE}\s+(?:and|or|plus|&)\s+(?!no\b|not\b|without\b|never\b)(?:{_LINK}\s+)?(?:{_FILLER}\s+){{0,2}}?"
                     rf"{_ANY_EXPOSURE}", re.I)
# Whole words only (review 21 Dec: "ready" inside "already" set a 20% cash floor); review 2: "reserved", "cashflow" still count.
_CASH_WORDS = re.compile(r"\b(?:liquid\w*|cash\w*|reserv\w*|buffer\w*|instant\w*|right away|accessib\w*|available any ?time|"
                         r"take out|ready|on hand)\b")
_DOLLAR_WORDS = re.compile(r"\b(?:dollars?|usdc?|us t-bills?)\b|\$")  # review 2: "USDC" is dollars


def _new_codes(known) -> Set[str]:
    """Stack 2's exposures this registry holds (empty on stack 1, whose registry is dollars and euros)."""
    return {code for code, _, _, _ in EXPOSURES if known and code in known}


def _tied(code: str, cl: str, m) -> bool:
    """True when the sentence ties the number at `m` to the asset `code` (see _TIE_AFTER / _TIE_BEFORE)."""
    return bool(_TIE_AFTER[code].search(cl[m.end():]) or _TIE_BEFORE[code].search(cl[:m.start()]))


def _num(m) -> float:
    return float(m.group(1).replace(",", ".")) / 100.0


def joined_codes(text: str, known) -> Set[str]:
    """Assets given one number together ("half in gold and bitcoin")."""
    codes = _new_codes(known)
    out: Set[str] = set()
    for m in _JOINED.finditer(_fractions_as_percent(text or "")):
        out |= {c for c in codes if _EXPOSURE_RX[c].search(m.group(0))}
    return out


def shares_in(text: str, code: str, known) -> List[float]:
    """Every share the text ties to `code`, read exactly as parse_thesis reads it (used to check the model's quotes)."""
    if code not in _new_codes(known):
        return []
    out: List[float] = []
    for clause in _CLAUSE_SPLIT.split(_fractions_as_percent(text or "")):
        cl = clause.lower()
        for m in _PCT_WIDE.finditer(cl):
            if _tied(code, cl, m):
                out.append(_num(m))
    return out


def _fmt(v: float) -> str:
    return f"{v * 100:g}%"


def _resolve_cap(caps: List[float], default: float, kind: str, ambiguities: List[str], confidence: Dict[str, float], key: str) -> float:
    """Apply the user's cap: the strictest if several conflict; a cap looser
    than the documented default is applied but flagged for confirmation."""
    if not caps:
        return default
    cap = min(caps)
    if len(set(caps)) > 1:
        ambiguities.append(f"Conflicting {kind} caps ({', '.join(_fmt(c) for c in caps)}); applied the strictest, {_fmt(cap)}.")
    if cap > default:
        ambiguities.append(f"Requested {kind} cap {_fmt(cap)} is looser than the {_fmt(default)} default; please confirm on the review screen.")
    confidence[key] = 0.95
    return cap


def parse_thesis(
    thesis: str,
    jurisdiction: str = "non-US",
    investor_class: str = "retail",
    known_exposures: Optional[Set[str]] = None,
) -> PolicyDraft:
    """
    Parse a plain-English investment thesis into a typed PolicyDraft.
    
    Offline deterministic execution:
    1. Extracts currency exposures and liquidity reserve requirements.
    2. Identifies target objectives and risk orientation.
    3. Flags unsupported assets outside the closed registry in ambiguities.
    4. Applies conservative fallback parameters and confidence penalties for vague inputs.
    """
    raw_text = _fractions_as_percent(thesis.strip())
    text_lower = raw_text.lower()
    ambiguities: List[str] = []
    confidence: Dict[str, float] = {}

    # Check for prompt vagueness (< 5 words or very short)
    is_vague = len(raw_text.split()) < 5

    # 1. Detect unsupported assets (Closed Universe Rule)
    # Check for known unregistered tickers/names
    for symbol in UNREGISTERED_SYMBOLS:
        if known_exposures and "BTC" in known_exposures and symbol in ("BTC", "BITCOIN"):
            continue  # step 20: stack 2's registry has (test) bitcoin
        pattern = rf"\b{re.escape(symbol.lower())}\b"
        if re.search(pattern, text_lower):
            ambiguities.append(
                f"Requested asset '{symbol}' is not part of the verified Stellar asset registry (Closed Universe Rule)."
            )
            confidence["unregistered_asset_detected"] = 0.20

    # 2. Percentages, read clause by clause (audit A2): each percentage is
    # interpreted with its own subject (issuer / asset / cash / currency) and
    # direction ("at most" vs "at least"); the user's caps reach the policy.
    currency_exposure: Dict[str, float] = {}
    exposure_max: Dict[str, float] = {}
    named_exposures: Set[str] = set()   # exposures given a share, or asked about
    new_codes = _new_codes(known_exposures)   # empty on stack 1: none of the step-20 reading runs there
    pct_rx = _PCT_WIDE if new_codes else _PCT
    for m in (_JOINED.finditer(raw_text) if new_codes else ()):
        both = [name for code, name, _, _ in EXPOSURES if code in new_codes and _EXPOSURE_RX[code].search(m.group(0))]
        named_exposures |= {code for code in new_codes if _EXPOSURE_RX[code].search(m.group(0))}
        ambiguities.append(f"You gave one share ({_fmt(_num(m))}) for {' and '.join(both)} together; "
                           f"say how much in each. Left out until you do.")
        raw_text = raw_text[:m.start(1)] + " " * (m.end(1) - m.start(1) + 1) + raw_text[m.end(1) + 1:]
    min_liquidity_sleeve: float = 0.10
    has_explicit_liquidity = False
    issuer_caps: List[float] = []
    asset_caps: List[float] = []

    for clause in _CLAUSE_SPLIT.split(raw_text):
        cl = clause.lower()
        for m in pct_rx.finditer(clause):
            pct = _num(m)
            is_max = bool(_MAX_WORDS.search(cl))
            is_min = bool(_MIN_WORDS.search(cl))
            issuer = bool(_ISSUER.search(cl) or (is_max and _COMPANY.search(cl)))
            if issuer or _ASSET.search(cl):
                kind = "issuer" if issuer else "single-asset"
                if is_min and not is_max:
                    ambiguities.append(f"A minimum per {kind.replace('single-', '')} ({_fmt(pct)}) is not supported; caps are maximums. Kept the default.")
                elif not (0.0 < pct <= 1.0):
                    ambiguities.append(f"Ignored impossible {kind} cap {_fmt(pct)}; kept the default.")
                else:
                    (issuer_caps if kind == "issuer" else asset_caps).append(pct)
                continue
            ctx_lower = cl[m.end():] + " " + cl[: m.start()]
            # Step 20: an asset word wins over the dollar, euro and cash words in the same clause ("20% of my dollars into
            # gold", "keep 20% in gold as a reserve").
            # Only where the registry holds the asset: stack 1 (known_exposures None) reads these words as before.
            hits = [code for code in sorted(new_codes) if _tied(code, cl, m)]
            if len(hits) > 1:
                names = " and ".join(name for code, name, _, _ in EXPOSURES if code in hits)
                ambiguities.append(f"One share ({_fmt(pct)}) next to {names}; say how much in each. Left out until you do.")
                named_exposures |= set(hits)
                continue
            if hits:
                code = hits[0]
                named_exposures.add(code)
                if not (0.0 < pct <= 1.0):
                    ambiguities.append(f"Ignored an impossible share {_fmt(pct)}.")
                    continue
                if code in currency_exposure and abs(currency_exposure[code] - pct) > 1e-9:
                    name = next(nm for c2, nm, _, _ in EXPOSURES if c2 == code)
                    ambiguities.append(f"Two shares for {name} ({_fmt(currency_exposure[code])}, {_fmt(pct)}); applied the lower.")
                    pct = min(pct, currency_exposure[code])
                currency_exposure[code] = pct
                if is_max and not is_min:
                    exposure_max[code] = min(pct, exposure_max.get(code, pct))
                continue
            # Check for liquidity sleeve
            # Everyday words count too (live 2 Dec 2026: "25% instant" was read as the 10% default).
            if _CASH_WORDS.search(ctx_lower):
                if is_max and not is_min:
                    ambiguities.append(f"A maximum cash share ({_fmt(pct)}) is not supported; the cash sleeve is a minimum (liquidity floor). Kept the default floor.")
                    continue
                if has_explicit_liquidity and pct != min_liquidity_sleeve:
                    ambiguities.append(f"Conflicting cash reserves ({_fmt(min_liquidity_sleeve)}, {_fmt(pct)}); applied the higher.")
                # Several readings: the higher floor is the safer one.
                min_liquidity_sleeve = max(pct, min_liquidity_sleeve) if has_explicit_liquidity else pct
                has_explicit_liquidity = True
                confidence["min_liquidity_sleeve"] = 0.95
                if pct < 0.10:
                    ambiguities.append(f"Requested cash reserve {_fmt(pct)} is below the 10% default; please confirm on the review screen.")
            # Check for USD / dollar exposure
            elif _DOLLAR_WORDS.search(ctx_lower):
                currency_exposure["USD"] = pct
            # Check for EUR / euro exposure
            elif _EURO.search(ctx_lower):
                currency_exposure["EUR"] = pct

    max_issuer_weight = _resolve_cap(issuer_caps, DEFAULT_MAX_ISSUER, "issuer", ambiguities, confidence, "max_issuer_weight")
    max_single_asset_weight = _resolve_cap(asset_caps, DEFAULT_MAX_SINGLE_ASSET, "single-asset", ambiguities, confidence,
                                           "max_single_asset_weight")

    # Step 4: a partial split leaves the rest in the vault currency (USD by
    # default; EUR when the dollar share is the one given) - "a third in euro"
    # means two thirds in dollars, not "drop every dollar asset".
    given = sum(currency_exposure.values())
    has_exposure = any(code in currency_exposure for code, _, _, _ in EXPOSURES)
    if currency_exposure and given < 0.999:
        rest = round(1.0 - given, 4)
        if "USD" not in currency_exposure:
            currency_exposure["USD"] = rest
        elif "EUR" not in currency_exposure and wants_euros(text_lower):
            currency_exposure["EUR"] = rest
        elif has_exposure:
            # Step 20: "20% in gold and 20% in dollars" leaves 60% unnamed; it stays in dollars, and we say so.
            currency_exposure["USD"] = round(currency_exposure["USD"] + rest, 4)
            ambiguities.append(f"You named {_fmt(given)}; the other {_fmt(rest)} is kept in dollars.")
    # A share named for ONE currency only ("20% in dollar T-bills") is about the
    # asset, not a currency mix: the whole basket is in that currency. Never for gold, bitcoin or foreign bonds.
    if len(currency_exposure) == 1 and next(iter(currency_exposure)) in ("USD", "EUR"):
        currency_exposure[next(iter(currency_exposure))] = 1.0
    # Step 20: an asset named with no share is asked about, not guessed (and left out until then).
    for code, name, _, _ in EXPOSURES:
        if code in named_exposures or code in currency_exposure or code not in new_codes:
            continue
        if _EXPOSURE_RX[code].search(text_lower) and not re.search(_NEGATED + _EXCLUDE_WORDS[code], text_lower):
            ambiguities.append(f"You mentioned {name} without a share; say how much (for example 10%). Left out until you do.")
    # Fallback for currency exposure if not parsed
    if currency_exposure:
        confidence["currency_exposure"] = 0.95
    else:
        # Default to USD if no currency mentioned
        if not wants_euros(text_lower) and "gbp" not in text_lower:
            currency_exposure["USD"] = 1.00
            confidence["currency_exposure"] = 0.40 if is_vague else 0.70
            ambiguities.append("No explicit currency distribution specified; defaulted to USD.")
        else:
            currency_exposure["EUR"] = 1.00
            confidence["currency_exposure"] = 0.40 if is_vague else 0.70

    # Fallback for liquidity sleeve if not explicitly extracted
    if not has_explicit_liquidity:
        if any(term in text_lower for term in ["runway", "safe", "treasury"]):
            min_liquidity_sleeve = 0.10
            confidence["min_liquidity_sleeve"] = 0.85
        else:
            min_liquidity_sleeve = 0.10  # conservative floor >= 0.05
            confidence["min_liquidity_sleeve"] = 0.50 if is_vague else 0.70
            if is_vague:
                ambiguities.append("No explicit liquidity floor requested; defaulted to 10% instant liquidity sleeve.")

    # 3. Determine Risk Tolerance
    if any(term in text_lower for term in ["safe", "runway", "capital preservation", "conservative", "t-bill"]):
        risk_tolerance = "conservative"
        confidence["risk_tolerance"] = 0.95
    elif any(term in text_lower for term in ["equities", "equity", "tech", "growth", "high yield", "aggressive"]):
        risk_tolerance = "growth"
        confidence["risk_tolerance"] = 0.85
    elif any(term in text_lower for term in ["moderate", "balanced"]):
        risk_tolerance = "moderate"
        confidence["risk_tolerance"] = 0.85
    else:
        # Conservative fallback for ambiguous requests
        risk_tolerance = "conservative"
        confidence["risk_tolerance"] = 0.45 if is_vague else 0.70
        ambiguities.append("Ambiguous risk orientation; defaulted to conservative risk tolerance.")

    # 4. Objectives extraction
    objectives: List[str] = []
    if "runway" in text_lower:
        objectives.append("preserve capital and extend runway")
    if "payroll" in text_lower:
        objectives.append("match operational payroll obligations")
    if "liquidity" in text_lower or has_explicit_liquidity:
        objectives.append("maintain instant liquidity reserve")
    if "t-bill" in text_lower or "treasury" in text_lower:
        objectives.append("earn sovereign t-bill yield")
    if "yield" in text_lower:
        objectives.append("generate sustainable yield")
    if "equities" in text_lower or "tech" in text_lower:
        objectives.append("equity growth exposure")

    if not objectives:
        objectives.append("capital preservation and short-term liquidity")
        confidence["objectives"] = 0.40
    else:
        confidence["objectives"] = 0.90 if not is_vague else 0.55

    # 5. Exclusions
    exclusions: List[str] = []
    if risk_tolerance == "conservative":
        exclusions.extend(["equity", "illiquid"])
    if "no crypto" in text_lower:
        exclusions.append("crypto")
    if "no lending" in text_lower:
        exclusions.append("lending")
    for code, _, _, excl in EXPOSURES:  # step 20: "no gold", "no bitcoin please", "nothing Brazilian"
        if code in _new_codes(known_exposures) and re.search(_NEGATED + _EXCLUDE_WORDS[code], text_lower):
            exclusions.append(excl)

    # 6. Yield orientation
    if any(term in text_lower for term in ["high yield", "maximize"]):
        target_yield_orientation = "maximize"
    elif any(term in text_lower for term in ["safe", "runway", "capital preservation",
                                             # 6 Dec 2026: plain earning words ask for yield too
                                             "earn", "yield", "interest", "treasur", "t-bill", "to work"]):
        target_yield_orientation = "secondary"
    else:
        target_yield_orientation = "secondary" if is_vague else "none"

    # Liquidity horizon hours
    liquidity_horizon_hours = 24
    confidence["liquidity_horizon_hours"] = 0.50 if is_vague else 0.90
    if is_vague:
        ambiguities.append("Prompt is brief; defaulted liquidity horizon to 24 hours.")

    return PolicyDraft(
        objectives=objectives,
        currency_exposure=currency_exposure,
        exposure_max=exposure_max,
        liquidity_horizon_hours=liquidity_horizon_hours,
        max_issuer_weight=max_issuer_weight,
        max_single_asset_weight=max_single_asset_weight,
        risk_tolerance=risk_tolerance,
        exclusions=exclusions,
        min_liquidity_sleeve=min_liquidity_sleeve,
        target_yield_orientation=target_yield_orientation,
        investor_class=investor_class,
        jurisdiction=jurisdiction,
        confidence=confidence,
        ambiguities=ambiguities,
    )
