"""Project 3 UI. Full-history fetch + quick-zoom range buttons."""

import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from project3_charts import data, indicators, trend, patterns, confluence
from shared.narrative import NarrativeEngine


# Every chart window pulls from the same 2-year fetch. `None` = full.
RANGE_BARS = {
    "1W":    5,
    "1M":    22,
    "3M":    66,
    "6M":    130,
    "1Y":    252,
    "Full":  None,
}

# 2 years ~ 504 trading bars: comfortably above SMA200's 200-bar
# minimum, ADX(14)'s ~28, Supertrend(10)'s ~20, MACD(12,26,9)'s ~35.
WARMUP_PERIOD = "2y"


@st.cache_data(ttl=600, show_spinner="Loading OHLCV data...")
def load_data(symbol: str, period: str):
    return data.fetch(symbol=symbol, period=period)


def render():
    st.title("Project 3 - AI Chart Intelligence")

    with st.sidebar:
        st.subheader("Chart settings")
        symbol = st.text_input("Symbol", value="RELIANCE.NS",
                               help="e.g. RELIANCE.NS, TCS.NS")
        show_ma = st.checkbox("Moving averages", value=True)
        show_bb = st.checkbox("Bollinger Bands", value=False)
        show_st = st.checkbox("Supertrend", value=False)
        show_vwap = st.checkbox("VWAP", value=False)
        rangeslider = st.checkbox(
            "Plotly range slider (drag to zoom)",
            value=False,
            help="Optional free-form zoom. The 1W–Full buttons above "
                 "the chart are usually faster.",
        )

    # ---- fetch 2 years ONCE for indicator warmup ----
    try:
        df_full = load_data(symbol, WARMUP_PERIOD)
    except Exception as e:
        st.error(f"Could not load {symbol}: {e}")
        return
    if df_full is None or len(df_full) < 30:
        st.error("Insufficient data for analysis.")
        return

    src = df_full.attrs.get("source", "unknown")

    # ---- compute indicators / trend / confluence on FULL history ----
    df_full = indicators.compute_all(df_full)
    t = trend.classify(df_full)
    c = confluence.evaluate(df_full)
    pr = patterns.support_resistance(df_full)

    # ---- quick-zoom buttons above the chart ----
    st.subheader("Price chart")
    top_row = st.columns([1, 6])
    with top_row[0]:
        st.caption("Window")
    with top_row[1]:
        selected = st.radio(
            "Window",
            list(RANGE_BARS.keys()),
            index=len(RANGE_BARS) - 1,     # default = Full
            horizontal=True,
            label_visibility="collapsed",
        )

    # ---- slice for the visible window (indicators already computed) ----
    n_requested = RANGE_BARS[selected]
    if n_requested is None:
        df = df_full
        n_bars = len(df_full)
    else:
        n_bars = min(n_requested, len(df_full))
        df = df_full.tail(n_bars)

    # ---- candlestick classification over FULL df (needs predecessors)
    #      but only report the visible window ----
    cs = patterns.candlesticks(df_full, lookback=n_bars)

    last = df.iloc[-1]

    st.caption(
        f"Data source: {src} · showing last {n_bars} of "
        f"{len(df_full)} bars ({selected} view); indicators, trend and "
        f"confluence computed on all {len(df_full)} bars."
    )

    # ---- metrics ----
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Close", f"{last['close']:.2f}")
    c2.metric("Trend", t[0], f"{t[1]} strength")
    c3.metric("Confluence", f"{c['agreement']}/5", c["bias"])
    c4.metric("RSI", f"{last['rsi']:.1f}")

    # ---- chart ----
    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.03,
        row_heights=[0.6, 0.2, 0.2],
        subplot_titles=("Price", "Volume", "RSI"))
    fig.add_trace(go.Candlestick(
        x=df.index, open=df["open"], high=df["high"],
        low=df["low"], close=df["close"], name="Price"),
        row=1, col=1)
    if show_ma:
        for n, color in [(20, "orange"), (50, "blue"), (200, "purple")]:
            fig.add_trace(go.Scatter(
                x=df.index, y=df[f"sma{n}"], name=f"SMA{n}",
                line=dict(color=color, width=1)), row=1, col=1)
    if show_bb:
        fig.add_trace(go.Scatter(x=df.index, y=df["bb_upper"],
                                 name="BB upper",
                                 line=dict(color="rgba(150,150,150,0.6)")),
                      row=1, col=1)
        fig.add_trace(go.Scatter(x=df.index, y=df["bb_lower"],
                                 name="BB lower",
                                 line=dict(color="rgba(150,150,150,0.6)")),
                      row=1, col=1)
    if show_st:
        fig.add_trace(go.Scatter(x=df.index, y=df["supertrend"],
                                 name="Supertrend",
                                 line=dict(color="green", width=1.5)),
                      row=1, col=1)
    if show_vwap:
        fig.add_trace(go.Scatter(x=df.index, y=df["vwap"], name="VWAP",
                                 line=dict(color="darkorange", dash="dot")),
                      row=1, col=1)
    if pr["support"]:
        fig.add_hline(y=pr["support"], line_dash="dash", line_color="green",
                      annotation_text=f"Support {pr['support']}",
                      row=1, col=1)
    if pr["resistance"]:
        fig.add_hline(y=pr["resistance"], line_dash="dash",
                      line_color="red",
                      annotation_text=f"Resistance {pr['resistance']}",
                      row=1, col=1)
    colors = ["green" if cc >= oo else "red"
              for oo, cc in zip(df["open"], df["close"])]
    fig.add_trace(go.Bar(x=df.index, y=df["volume"], name="Volume",
                         marker_color=colors, showlegend=False),
                  row=2, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df["rsi"], name="RSI",
                             line=dict(color="purple", width=1.5)),
                  row=3, col=1)
    fig.add_hline(y=70, line_dash="dot", line_color="red", row=3, col=1)
    fig.add_hline(y=30, line_dash="dot", line_color="green", row=3, col=1)
    fig.update_layout(
        height=760,
        xaxis_rangeslider_visible=rangeslider,
        margin=dict(l=20, r=20, t=40, b=20),
        legend=dict(orientation="h", y=1.06, x=0),
    )
    fig.update_yaxes(range=[0, 100], row=3, col=1)
    st.plotly_chart(fig, use_container_width=True)

    # ---- confluence ----
    st.subheader("Confluence engine")
    col1, col2 = st.columns(2)
    with col1:
        g = c["groups"]
        vals = [1 if v > 0 else -1 if v < 0 else 0 for v in g.values()]
        colors = ["seagreen" if v > 0 else "firebrick" if v < 0 else "gray"
                  for v in vals]
        texts = ["+" if v > 0 else "-" if v < 0 else "0" for v in vals]
        fig = go.Figure(go.Bar(x=list(g.keys()), y=vals,
                               marker_color=colors,
                               text=texts, textposition="auto"))
        fig.update_layout(
            title=f"Bias: {c['bias']} ({c['strength']})",
            yaxis=dict(tickmode="array", tickvals=[-1, 0, 1],
                       ticktext=["Bearish", "Neutral", "Bullish"]),
            yaxis_range=[-1.4, 1.4], height=300,
            margin=dict(l=20, r=20, t=40, b=20))
        st.plotly_chart(fig, use_container_width=True)
    with col2:
        st.markdown("**Indicator snapshot**")
        st.markdown(f"- **RSI(14):** {last['rsi']:.1f}")
        st.markdown(f"- **MACD hist:** {last['macd_hist']:+.3f}")
        st.markdown(f"- **ADX:** {last['adx']:.1f}")
        st.markdown(f"- **Supertrend:** "
                    f"{'up' if last['st_dir'] == 1 else 'down'}")
        vol_ratio = (last["volume"]
                     / df_full["volume"].rolling(20).mean().iloc[-1])
        st.markdown(f"- **Volume vs 20d:** {vol_ratio:.2f}x")
        if pr["support"]:
            st.markdown(f"- **Support:** {pr['support']}")
        if pr["resistance"]:
            st.markdown(f"- **Resistance:** {pr['resistance']}")

    # ---- candlestick classification ----
    st.subheader(f"Candlestick classification (last {n_bars} bars)")
    st.caption(
        "**★** named pattern · **·** shape description when no "
        "canonical pattern applies. Every bar is classified."
    )
    if cs:
        table_rows = []
        for r in cs:
            marker = "★" if r["has_pattern"] else "·"
            table_rows.append({
                "": marker,
                "Date": r["date"],
                "Close": f"{r['close']:.2f}",
                "Direction": r["direction"].capitalize(),
                "Classification": r["summary"],
            })
        st.dataframe(table_rows, use_container_width=True,
                     hide_index=True)
    else:
        st.caption("Insufficient data for pattern analysis.")

    # ---- AI Lens ----
    st.subheader("AI Lens")
    ne = NarrativeEngine(use_llm=True)
    recent_patterns = [r["summary"] for r in cs if r["has_pattern"]][-3:]
    pattern_hint = ("; ".join(recent_patterns) if recent_patterns
                    else "no canonical patterns in the visible window")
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
        })
    st.info(narrative["text"])
    st.caption(f"Source: {narrative['source']}")
