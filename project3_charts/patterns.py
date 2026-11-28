"""Candlestick and support/resistance pattern detection.

Detects single-bar, two-bar and three-bar formations. Every bar gets a
summary line, even when no canonical pattern applies, so the UI never
needs to say "no candlestick pattern detected".

Patterns detected
-----------------
Single-bar: Doji (standard, long-legged, dragonfly, gravestone),
    Hammer, Hanging Man, Inverted Hammer, Shooting Star, Spinning Top,
    Bullish/Bearish Marubozu, Bullish/Bearish Belt Hold.
Two-bar:    Bullish/Bearish Engulfing, Piercing Line, Dark Cloud Cover,
    Bullish/Bearish Harami, Tweezer Top, Tweezer Bottom.
Three-bar:  Morning Star, Evening Star, Three White Soldiers,
    Three Black Crows.
Fallback:   size + direction + wick description (e.g. "Long bullish
    candle with lower wick"), so every bar has a non-empty summary.
"""


# --------------------------------------------------------------- helpers
def _bar_metrics(o, h, l, c):
    body = abs(c - o)
    rng = max(h - l, 1e-9)
    upper = h - max(o, c)
    lower = min(o, c) - l
    direction = "bullish" if c > o else "bearish" if c < o else "flat"
    return {
        "body": body, "range": rng, "upper": upper, "lower": lower,
        "body_ratio": body / rng,
        "upper_ratio": upper / rng,
        "lower_ratio": lower / rng,
        "direction": direction,
    }


def _trend_context(df, lookback):
    """Approximate short-term trend over the window just before the
    last `lookback` bars. Used to distinguish reversal patterns from
    their same-shaped continuations (Hammer vs Hanging Man)."""
    if len(df) < lookback + 20:
        return "neutral"
    base = df["close"].iloc[-lookback - 20:-lookback]
    recent = df["close"].iloc[-lookback:]
    if len(base) == 0 or len(recent) == 0:
        return "neutral"
    base_mean = float(base.mean())
    recent_mean = float(recent.mean())
    if recent_mean > base_mean * 1.01:
        return "up"
    if recent_mean < base_mean * 0.99:
        return "down"
    return "neutral"


# ------------------------------------------------------ single-bar rules
def _single_bar(m, at_top, at_bottom):
    """Return a list of single-bar pattern names, or [] if none apply."""
    br, ur, lr = m["body_ratio"], m["upper_ratio"], m["lower_ratio"]
    d = m["direction"]

    # --- Doji family (very small body) ---
    if br < 0.10:
        if lr > 0.6 and ur < 0.1:
            return ["Dragonfly Doji"]
        if ur > 0.6 and lr < 0.1:
            return ["Gravestone Doji"]
        if ur > 0.3 and lr > 0.3:
            return ["Long-legged Doji"]
        return ["Doji"]

    # --- Hammer / Hanging Man (long lower wick, small body near top) ---
    if lr > 2 * br and ur < br and br < 0.4:
        if at_bottom:
            return ["Hammer"]
        if at_top:
            return ["Hanging Man"]
        return ["Hammer-like (no clear trend)"]

    # --- Inverted Hammer / Shooting Star (long upper wick) ---
    if ur > 2 * br and lr < br and br < 0.4:
        if at_bottom:
            return ["Inverted Hammer"]
        if at_top:
            return ["Shooting Star"]
        return ["Shooting-Star-like (no clear trend)"]

    # --- Spinning Top (small body, both wicks > body) ---
    if br < 0.30 and ur > br and lr > br:
        return ["Spinning Top"]

    # --- Marubozu (almost no wicks) ---
    if br > 0.90:
        return ["Bullish Marubozu" if d == "bullish"
                else "Bearish Marubozu"]

    # --- Belt Hold (strong body, one wick missing) ---
    if br > 0.65 and lr < 0.03:
        return ["Bullish Belt Hold" if d == "bullish"
                else "Bearish Belt Hold"]
    if br > 0.65 and ur < 0.03:
        return ["Bullish Belt Hold (at top)" if d == "bullish"
                else "Bearish Belt Hold (at bottom)"]

    return []


# -------------------------------------------------------- two-bar rules
def _two_bar(df, i, m_cur):
    """Return list of two-bar pattern names ending at bar i."""
    pats = []
    po = df["open"].iloc[i - 1]
    ph = df["high"].iloc[i - 1]
    pl = df["low"].iloc[i - 1]
    pc = df["close"].iloc[i - 1]
    o = df["open"].iloc[i]
    c = df["close"].iloc[i]
    m_prev = _bar_metrics(po, ph, pl, pc)
    prev_dir = m_prev["direction"]
    cur_dir = m_cur["direction"]

    # Engulfing / Piercing / Harami (bullish sequence)
    if prev_dir == "bearish" and cur_dir == "bullish":
        if c > po and o < pc and m_cur["body"] > m_prev["body"]:
            pats.append("Bullish Engulfing")
        elif o < pl and c > (po + pc) / 2 and c < po:
            pats.append("Piercing Line")
        elif (m_cur["body"] < m_prev["body"]
              and max(o, c) < po and min(o, c) > pc):
            pats.append("Bullish Harami")

    # Engulfing / Dark Cloud / Harami (bearish sequence)
    elif prev_dir == "bullish" and cur_dir == "bearish":
        if c < po and o > pc and m_cur["body"] > m_prev["body"]:
            pats.append("Bearish Engulfing")
        elif o > ph and c < (po + pc) / 2 and c > po:
            pats.append("Dark Cloud Cover")
        elif (m_cur["body"] < m_prev["body"]
              and max(o, c) < po and min(o, c) > pc):
            pats.append("Bearish Harami")

    # Tweezer top / bottom (near-equal highs or lows, direction flip)
    if prev_dir != cur_dir:
        hi_now = df["high"].iloc[i]
        lo_now = df["low"].iloc[i]
        if abs(ph - hi_now) / max(ph, 1e-9) < 0.001:
            pats.append("Tweezer Top")
        if abs(pl - lo_now) / max(pl, 1e-9) < 0.001:
            pats.append("Tweezer Bottom")

    return pats


# ------------------------------------------------------ three-bar rules
def _three_bar(df, i, m_cur):
    """Return list of three-bar pattern names ending at bar i."""
    pats = []
    b1o, b1h, b1l, b1c = (df["open"].iloc[i - 2], df["high"].iloc[i - 2],
                          df["low"].iloc[i - 2], df["close"].iloc[i - 2])
    b2o, b2h, b2l, b2c = (df["open"].iloc[i - 1], df["high"].iloc[i - 1],
                          df["low"].iloc[i - 1], df["close"].iloc[i - 1])
    b3o, b3h, b3l, b3c = (df["open"].iloc[i], df["high"].iloc[i],
                          df["low"].iloc[i], df["close"].iloc[i])
    m1 = _bar_metrics(b1o, b1h, b1l, b1c)
    m2 = _bar_metrics(b2o, b2h, b2l, b2c)

    # Morning Star: big bearish, small middle, big bullish closing
    # above the midpoint of the first body
    if (m1["direction"] == "bearish" and m1["body_ratio"] > 0.5
            and m2["body_ratio"] < 0.30
            and m_cur["direction"] == "bullish"
            and m_cur["body_ratio"] > 0.5
            and b3c > (b1o + b1c) / 2):
        pats.append("Morning Star")

    # Evening Star: mirror
    if (m1["direction"] == "bullish" and m1["body_ratio"] > 0.5
            and m2["body_ratio"] < 0.30
            and m_cur["direction"] == "bearish"
            and m_cur["body_ratio"] > 0.5
            and b3c < (b1o + b1c) / 2):
        pats.append("Evening Star")

    # Three White Soldiers: three rising strong bullish bars
    if (m1["direction"] == "bullish" and m2["direction"] == "bullish"
            and m_cur["direction"] == "bullish"
            and all(x["body_ratio"] > 0.5 for x in (m1, m2, m_cur))
            and b2c > b1c and b3c > b2c
            and b2o > b1o and b3o > b2o):
        pats.append("Three White Soldiers")

    # Three Black Crows: mirror
    if (m1["direction"] == "bearish" and m2["direction"] == "bearish"
            and m_cur["direction"] == "bearish"
            and all(x["body_ratio"] > 0.5 for x in (m1, m2, m_cur))
            and b2c < b1c and b3c < b2c
            and b2o < b1o and b3o < b2o):
        pats.append("Three Black Crows")

    return pats


# ------------------------------------------------------------ fallback
def _fallback(m):
    """Description for a bar that matched no canonical pattern."""
    br, ur, lr = m["body_ratio"], m["upper_ratio"], m["lower_ratio"]
    d = m["direction"]
    size = "Long" if br > 0.6 else "Small" if br < 0.25 else "Medium"
    if d == "bullish":
        text = f"{size} bullish candle"
    elif d == "bearish":
        text = f"{size} bearish candle"
    else:
        text = "Indecision bar"
    if ur > 2 * br and lr < br:
        text += " with upper wick"
    elif lr > 2 * br and ur < br:
        text += " with lower wick"
    elif ur > br and lr > br:
        text += " with balanced wicks"
    elif ur < 0.03 and lr < 0.03:
        text += " (no wicks)"
    return text


# ------------------------------------------------------- classify one
def _classify_bar(df, i, ctx):
    o = df["open"].iloc[i]
    h = df["high"].iloc[i]
    l = df["low"].iloc[i]
    c = df["close"].iloc[i]
    m = _bar_metrics(o, h, l, c)
    at_top = ctx == "up"
    at_bottom = ctx == "down"

    canonical = []
    if i - 1 >= -len(df):
        canonical += _two_bar(df, i, m)
    if i - 2 >= -len(df):
        canonical += _three_bar(df, i, m)
    single = _single_bar(m, at_top, at_bottom)
    if single:
        canonical = single + canonical  # single-bar context first

    if canonical:
        patterns = canonical
        has_pattern = True
    else:
        patterns = [_fallback(m)]
        has_pattern = False

    return {
        "date": str(df.index[i].date()),
        "close": float(c),
        "direction": m["direction"],
        "patterns": patterns,
        "summary": ", ".join(patterns),
        "has_pattern": has_pattern,
    }


# -------------------------------------------------------- public API
def candlesticks(df, lookback=10):
    """Classify the last `lookback` bars. Always returns one entry per
    bar, each with a non-empty `summary`. Falls back to a shape-based
    description when no canonical pattern matches."""
    if len(df) < 5:
        return []
    ctx = _trend_context(df, lookback)
    n = len(df)
    rows = []
    for i in range(max(-lookback, -n + 2), 0):
        rows.append(_classify_bar(df, i, ctx))
    return rows


def support_resistance(df, window=10):
    highs = df["high"].rolling(window, center=True).max()
    lows = df["low"].rolling(window, center=True).min()
    res = [float(x) for x in df["high"][df["high"] == highs].tail(3)]
    sup = [float(x) for x in df["low"][df["low"] == lows].tail(3)]
    return {
        "resistance": round(max(res), 2) if res else None,
        "support": round(min(sup), 2) if sup else None,
    }
