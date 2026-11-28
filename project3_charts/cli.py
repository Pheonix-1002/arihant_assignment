"""Run: python -m project3_charts.cli"""

from shared.narrative import NarrativeEngine
from . import data, indicators, trend, patterns, confluence


def main():
    df = data.fetch()
    src = df.attrs.get("source", "unknown")
    df = indicators.compute_all(df)
    t = trend.classify(df)
    c = confluence.evaluate(df)
    pr = patterns.support_resistance(df)
    cs = patterns.candlesticks(df, lookback=10)
    last = df.iloc[-1]

    print("=" * 72)
    print(f"AI CHART SUMMARY - {df.index[-1].date()}")
    print(f"Data source: {src}")
    print("=" * 72)
    print(f"Close: {last['close']:.2f}   "
          f"Trend: {t[0]} ({t[1]} strength)")
    print(f"Confluence: {c['agreement']}/5   Bias: {c['bias']}")
    print(f"Groups: {c['groups']}")
    print(f"Support: {pr['support']}   Resistance: {pr['resistance']}")
    print(f"RSI: {last['rsi']:.1f}   "
          f"MACD hist: {last['macd_hist']:+.3f}   "
          f"ADX: {last['adx']:.1f}   "
          f"Supertrend: {'up' if last['st_dir'] == 1 else 'down'}")
    vol_ratio = last["volume"] / df["volume"].rolling(20).mean().iloc[-1]
    print(f"Volume vs 20d: {vol_ratio:.2f}x")
    if c["conflicts"]:
        print(f"Conflicts: {', '.join(c['conflicts'])}")
    print()

    # ---- candlestick patterns (every bar classified) ----
    print("-" * 72)
    print("CANDLESTICK CLASSIFICATION (last 10 bars)")
    print("  ★ = canonical pattern    · = shape description (no named pattern)")
    print("-" * 72)
    for row in cs:
        marker = "★" if row["has_pattern"] else "·"
        print(f"  {marker} {row['date']}   "
              f"close {row['close']:>10.2f}   "
              f"{row['direction']:<8}   {row['summary']}")
    print()

    # ---- AI Lens ----
    ne = NarrativeEngine(use_llm=True)
    recent_patterns = [r["summary"] for r in cs if r["has_pattern"]][-3:]
    pattern_hint = ("; ".join(recent_patterns) if recent_patterns
                    else "no canonical patterns in the last 10 bars")
    narrative = ne.synthesize(
        "Bias is {bias} ({strength}). Trend groups aligned: "
        "{agree} of 5. Key resistance: {res}. Support: {sup}. "
        "Recent candlestick context: {pats}. "
        "Invalidation: close below {sup}.",
        {
            "bias": c["bias"], "strength": c["strength"],
            "agree": c["agreement"], "res": pr["resistance"],
            "sup": pr["support"], "pats": pattern_hint,
            "confidence": c["strength"],
        },
    )
    print("AI LENS")
    print(f"  {narrative['text']}")
    print(f"  [source: {narrative['source']}]")


if __name__ == "__main__":
    main()
