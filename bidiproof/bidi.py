"""Minimal UAX #9 (Unicode Bidirectional Algorithm) implementation.

Scope: full explicit embedding/override (LRE/RLE/PDF/LRO/RLO) plus the
isolate set (LRI/RLI/FSI/PDI), implicit weak (W) and neutral (N) rules,
L1 whitespace reset and L2 level-based reordering.  Arabic letters are
treated as R (no AN/AL distinction beyond Arabic-Indic digits); no L3/L4
mirroring is performed because the proofing tool works on raw codepoints.
"""

import unicodedata

L, R, EN, ES, ET, AN, CS, BN, B, S, WS, ON, NSM = range(13)

_NAME2TYPE = {
    "L": L, "R": R, "AL": R, "EN": EN, "ES": ES, "ET": ET, "AN": AN,
    "CS": CS, "BN": BN, "B": B, "S": S, "WS": WS, "ON": ON, "NSM": NSM,
    "LRE": BN, "RLE": BN, "LRO": BN, "RLO": BN, "PDF": BN,
    "LRI": BN, "RLI": BN, "FSI": BN, "PDI": BN,
}

LRE = chr(0x202A)
RLE = chr(0x202B)
PDF = chr(0x202C)
LRO = chr(0x202D)
RLO = chr(0x202E)
LRI = chr(0x2066)
RLI = chr(0x2067)
FSI = chr(0x2068)
PDI = chr(0x2069)
_LIKE_EMBED = (LRE, RLE, LRO, RLO, LRI, RLI, FSI)
_ISOLATE = (LRI, RLI)

_type_cache: dict[int, int] = {}


def ctype(ch: str) -> int:
    cp = ord(ch)
    t = _type_cache.get(cp)
    if t is None:
        t = _NAME2TYPE.get(unicodedata.bidirectional(ch), ON)
        _type_cache[cp] = t
    return t


def base_direction(text: str, types=None) -> int:
    """PD3: paragraph embedding level.

    First strong type outside isolate runs decides; FSI content is
    skipped.  Embedding/override content is NOT skipped.  If no strong
    type is found anywhere, level 0 (LTR) is used.
    """
    depth = 0
    for idx, ch in enumerate(text):
        if ch in (LRI, RLI, FSI):
            depth += 1
            continue
        if ch == PDI:
            if depth > 0:
                depth -= 1
            continue
        if depth > 0:
            continue
        t = types[idx] if types is not None else ctype(ch)
        if t == L:
            return 0
        if t == R:
            return 1
    return 0


def _fsi_is_rtl(text: str, start: int) -> bool:
    depth = 1
    i = start + 1
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in (LRI, RLI, FSI):
            depth += 1
        elif ch == PDI:
            depth -= 1
            if depth == 0:
                break
        elif depth == 1:
            t = ctype(ch)
            if t == R:
                return True
            if t == L:
                return False
        i += 1
    return True


def _least_greater(level: int, rtl: bool) -> int:
    """X1: least level above `level` whose parity matches rtl (odd=R)."""
    cand = level + 1
    if rtl:
        return cand if cand % 2 else cand + 1
    return cand if cand % 2 == 0 else cand + 1


def explicit_levels(text: str, base: int, types=None):
    """X-rules. Returns (levels, types) arrays; controls typed BN."""
    n = len(text)
    levels = [0] * n
    overrides = ["N"] * n
    if types is None:
        types = [ctype(ch) for ch in text]
    else:
        types = types[:]  # caller's type array must not be mutated
    # stack entries: [level, override, is_isolate]
    stack = [[base, "N", False]]
    overflow_iso = 0
    overflow_emb = 0

    for i, ch in enumerate(text):
        top = stack[-1]
        if ch in _LIKE_EMBED:
            kind = ch
            if kind == FSI:
                kind = RLI if _fsi_is_rtl(text, i) else LRI
            rtl = kind in (RLE, RLO, RLI)
            new_level = _least_greater(top[0], rtl)
            is_iso = kind in _ISOLATE
            if len(stack) < 62 and overflow_iso == 0 and overflow_emb == 0:
                if is_iso:
                    ov = "N"
                else:
                    ov = "R" if kind == RLO else ("L" if kind == LRO else "N")
                stack.append([new_level, ov, is_iso])
                levels[i] = new_level
            else:
                if is_iso:
                    overflow_iso += 1
                else:
                    overflow_emb += 1
                levels[i] = top[0]
            overrides[i] = "N"
            types[i] = BN
        elif ch == PDF:
            types[i] = BN
            if top[2]:
                levels[i] = top[0]  # X6: PDF matching an isolate is ignored
            elif overflow_emb:
                overflow_emb -= 1
                levels[i] = top[0]
            elif len(stack) > 1:
                levels[i] = top[0]
                stack.pop()
            else:
                levels[i] = top[0]
        elif ch == PDI:
            types[i] = BN
            if overflow_iso:
                overflow_iso -= 1
                levels[i] = top[0]
            elif len(stack) > 1:
                levels[i] = top[0]
                while len(stack) > 1 and not stack[-1][2]:
                    stack.pop()
                if len(stack) > 1:
                    stack.pop()
            else:
                levels[i] = top[0]
        else:
            levels[i] = top[0]
            overrides[i] = top[1]

    # Apply override statuses to forced types.
    for i, ov in enumerate(overrides):
        if ov == "L":
            types[i] = L
        elif ov == "R":
            types[i] = R
    return levels, types


def _prev_kept(types, j):
    k = j - 1
    while k >= 0 and types[k] == BN:
        k -= 1
    return k


def _next_kept(types, j):
    k = j + 1
    n = len(types)
    while k < n and types[k] == BN:
        k += 1
    return k if k < n else -1


def resolve_levels(text: str, base: int | None = None):
    """Full paragraph resolution. Returns (levels, types) with controls BN."""
    raw_types = [ctype(ch) for ch in text]
    if base is None:
        base = base_direction(text, raw_types)
    from ._native import bridge
    if bridge.native_available():
        return bridge.explicit_then_resolve(text, raw_types, base)
    levels, types = explicit_levels(text, base, raw_types)
    return _resolve_from_explicit(text, levels, types, base)


def _resolve_from_explicit(text, levels, types, base):
    n = len(text)

    # W1: NSM takes the type of the previous kept character.
    for i in range(n):
        if types[i] == NSM:
            k = _prev_kept(types, i)
            types[i] = types[k] if k >= 0 else (R if base % 2 else L)

    # W4: ES/CS between numbers.
    for i in range(n):
        t = types[i]
        if t == ES or t == CS:
            p = _prev_kept(types, i)
            q = _next_kept(types, i)
            if p >= 0 and q >= 0:
                if t == ES and types[p] == EN and types[q] == EN:
                    types[i] = EN
                elif t == CS and types[p] == EN and types[q] == EN:
                    types[i] = EN
                elif t == CS and types[p] == AN and types[q] == AN:
                    types[i] = AN

    # W5: ET run adjacent to EN becomes EN.
    i = 0
    while i < n:
        if types[i] == ET:
            j = i
            while j < n and (types[j] == ET or types[j] == BN):
                j += 1
            p = _prev_kept(types, i)
            q = j if j < n else -1
            if (p >= 0 and types[p] == EN) or (q >= 0 and types[q] == EN):
                for k in range(i, j):
                    if types[k] == ET:
                        types[k] = EN
            i = j
        else:
            i += 1

    # W6/W7.
    for i in range(n):
        t = types[i]
        if t in (ES, ET, CS):
            types[i] = ON
        elif t == EN:
            p = _prev_kept(types, i)
            if p >= 0 and types[p] == L:
                types[i] = L

    # N1: neutral runs between matching strong types take that level.
    def strong(t):
        if t == L:
            return "L"
        if t == R:
            return "R"
        return None

    i = 0
    while i < n:
        if types[i] in (ON, WS, S, B):
            j = i
            while j < n and types[j] in (ON, WS, S, B, BN):
                j += 1
            p = _prev_kept(types, i)
            q = j if j < n else -1
            ls = strong(types[p]) if p >= 0 else None
            rs = strong(types[q]) if q >= 0 else None
            if ls is not None and ls == rs:
                enclosing = levels[p]
                lvl = enclosing if ls == "L" else (
                    enclosing + 1 if enclosing % 2 == 0 else enclosing)
                for k in range(i, j):
                    if types[k] != BN:
                        levels[k] = lvl
            i = j
        else:
            i += 1

    # N2: unresolved neutrals take paragraph level.
    for i in range(n):
        if types[i] in (ON, WS, S, B):
            levels[i] = base

    # I2: R/L flip onto embedding parity; EN/AN go to the next level of
    # opposite parity (even level -> +2, odd level -> +1).
    for i in range(n):
        t = types[i]
        if t == BN:
            continue
        if t in (EN, AN):
            levels[i] += 2 if levels[i] % 2 == 0 else 1
        elif levels[i] % 2 == 0:
            if t == R:
                levels[i] += 1
        else:
            if t == L:
                levels[i] += 1

    # L1 (paragraph granularity; per-line reset happens in layout).
    for i in range(n - 1, -1, -1):
        if types[i] == WS:
            levels[i] = base
        elif types[i] != BN:
            break
    for i in range(n):
        if types[i] == S or types[i] == B:
            levels[i] = base
            k = i - 1
            while k >= 0 and types[k] == WS:
                levels[k] = base
                k -= 1

    return levels, types


def reorder(levels, types, lo=0, hi=None):
    """L2 reordering on index range [lo, hi), with per-line L1 reset.

    Returns kept logical indices in visual order (BN/control chars dropped).
    """
    if hi is None:
        hi = len(levels)
    from ._native import bridge
    if bridge.native_available():
        return bridge.reorder(levels, types, lo, hi)
    return _reorder_py(levels, types, lo, hi)


def _reorder_py(levels, types, lo, hi):
    base = levels[lo] if lo < hi else 0
    idx = [i for i in range(lo, hi) if types[i] != BN]
    if not idx:
        return idx
    # L1 only changes trailing WS levels; skip the copy entirely otherwise.
    has_trailing_ws = False
    for k in range(len(idx) - 1, -1, -1):
        i = idx[k]
        if types[i] == WS:
            has_trailing_ws = True
        elif types[i] != BN:
            break
    if has_trailing_ws:
        line_levels = levels[:]
        for k in range(len(idx) - 1, -1, -1):
            i = idx[k]
            if types[i] == WS:
                line_levels[i] = base
            elif types[i] != BN:
                break
    else:
        line_levels = levels
    peak = max(line_levels[i] for i in idx)
    for lvl in range(peak, 0, -1):
        a = 0
        m = len(idx)
        while a < m:
            if line_levels[idx[a]] < lvl:
                a += 1
                continue
            b = a
            while b < m and line_levels[idx[b]] >= lvl:
                b += 1
            idx[a:b] = idx[a:b][::-1]
            a = b
    return idx


def visual_line(text: str, width: int, base: int | None = None):
    """Convenience: resolve one paragraph and return its wrapped visual lines.

    Each line is a list of logical indices in visual order.
    """
    if base is None:
        base = base_direction(text)
    levels, types = resolve_levels(text, base)
    kept = [i for i, t in enumerate(types) if t != BN]
    lines = []
    for s in range(0, len(kept), width):
        chunk = kept[s:s + width]
        lines.append(reorder(levels, types, chunk[0], chunk[-1] + 1))
    return lines
