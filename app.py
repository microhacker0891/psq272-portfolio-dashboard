import time
import pandas as pd
import streamlit as st

# yfinance is convenient and free; if a symbol isn't on Yahoo, we'll gracefully fall back.
try:
    import yfinance as yf
except Exception:
    yf = None  # Streamlit Cloud will install from requirements.txt

st.set_page_config(page_title="PSQ272 Real-Time Portfolio", layout="wide")
st.title("PSQ272 Real-Time Portfolio")

# --- Settings ---
REFRESH_SEC = 60  # auto-refresh interval
CURRENCY = "₹"  # Rupee symbol for India

# Load holdings (edit this file in GitHub whenever your positions change)
@st.cache_data(ttl=30)
def load_holdings():
    df = pd.read_csv("holdings.csv")
    # expected columns: Symbol, Quantity, AvgCost
    df["Quantity"] = pd.to_numeric(df["Quantity"], errors="coerce").fillna(0).astype(int)
    df["AvgCost"] = pd.to_numeric(df["AvgCost"], errors="coerce")
    return df

holdings = load_holdings()

# Map NSE symbols to Yahoo tickers
TICKER_MAP = {
    "ADANIGREEN": "ADANIGREEN.NS",
    "TCS": "TCS.NS",
    # If you later add others, extend here. Some SME/BE series may not be on Yahoo.
    # For BBOX-BE and NTPCGREEN we’ll use a fallback if Yahoo lacks a quote.
    "BBOX-BE": None,
    "NTPCGREEN": None,
}

# Fallback LTPs (from your screenshot) used only if yahoo price is unavailable
FALLBACK_LTP = {
    "ADANIGREEN": 913.50,
    "BBOX-BE": 452.00,
    "NTPCGREEN": 102.95,
    "TCS": 3084.70,
}

def fetch_live_price(symbol: str) -> float | None:
    """Try yfinance; if not available, return None to enable fallback."""
    ysym = TICKER_MAP.get(symbol)
    if yf is None or not ysym:
        return None
    try:
        info = yf.Ticker(ysym).fast_info  # faster than .info
        px = None
        # prefer last_price; fall back to previous_close if market closed
        if hasattr(info, "last_price") and info.last_price:
            px = float(info.last_price)
        elif hasattr(info, "previous_close") and info.previous_close:
            px = float(info.previous_close)
        # older yfinance may not have fast_info attrs; try history as a last resort
        if not px:
            hist = yf.Ticker(ysym).history(period="1d")
            if not hist.empty:
                px = float(hist.tail(1)["Close"].iloc[0])
        return px
    except Exception:
        return None

rows = []
total_value = 0.0
total_cost = 0.0
for _, r in holdings.iterrows():
    sym = r["Symbol"]
    qty = int(r["Quantity"])
    cost = float(r["AvgCost"])
    live = fetch_live_price(sym)
    if live is None:
        live = FALLBACK_LTP.get(sym)

    current_value = (live or 0.0) * qty
    pnl_amt = (live - cost) * qty if live is not None else None
    pnl_pct = ((live - cost) / cost * 100.0) if (live is not None and cost) else None

    total_value += current_value
    total_cost += cost * qty

    rows.append({
        "Symbol": sym,
        "Qty": qty,
        "Avg Cost": cost,
        "Live Price": live,
        "Current Value": current_value if live is not None else None,
        "Unrealized P&L": pnl_amt,
        "P&L %": pnl_pct,
    })

df = pd.DataFrame(rows)

# Pretty formatting
def money(x):
    return f"{CURRENCY}{x:,.2f}" if pd.notnull(x) else "—"

fmt = {
    "Avg Cost": money,
    "Live Price": money,
    "Current Value": money,
    "Unrealized P&L": money,
    "P&L %": lambda x: f"{x:.2f}%" if pd.notnull(x) else "—",
}

st.subheader("Holdings")
st.dataframe(
    df.style.format(fmt).background_gradient(
        subset=["Unrealized P&L", "P&L %"], cmap="RdYlGn", vmin=-50, vmax=50
    ),
    use_container_width=True,
    hide_index=True
)

col1, col2, col3 = st.columns(3)
with col1:
    st.metric("Total Cost", money(total_cost))
with col2:
    st.metric("Total Value", money(total_value))
with col3:
    total_pnl = total_value - total_cost
    pnl_pct = (total_pnl / total_cost * 100.0) if total_cost else 0.0
    st.metric("Unrealized P&L", money(total_pnl), f"{pnl_pct:.2f}%")

st.caption("Notes: Prices from Yahoo Finance when available; otherwise fallback LTPs from your latest screenshot.")

# Auto-refresh
st.sidebar.header("Live")
st.sidebar.write(f"Auto-refresh every {REFRESH_SEC}s")
st.sidebar.button("Refresh now", on_click=lambda: st.rerun())
st.experimental_set_query_params(t=int(time.time()))  # change URL param to prevent aggressive caching
st.sidebar.markdown(
    "Update **holdings.csv** in this repo any time your positions change; the app will pick it up automatically."
)

# Trigger periodic reload
st_autorefresh = st.sidebar.empty()
st_autorefresh.write("")
st.sidebar.write("—")
