import yfinance as yf


def get_numeric_price(ticker: str) -> float | None:
    try:
        t = yf.Ticker(ticker)
        price = t.fast_info.last_price
        if price is None:
            return None
        return float(price)
    except Exception:
        return None


def get_price(ticker: str) -> str:
    try:
        t = yf.Ticker(ticker)
        info = t.fast_info
        price = info.last_price
        if price is None:
            return f"Could not find a price for {ticker.upper()}. Is the ticker correct?"
        base = f"{ticker.upper()}: ${price:,.2f}"
        try:
            prev_close = getattr(info, "previous_close", None)
            if prev_close:
                change = price - prev_close
                change_pct = (change / prev_close) * 100
                sign = "+" if change >= 0 else ""
                base += f" ({sign}{change:,.2f}, {sign}{change_pct:.2f}%)"
        except Exception:
            pass
        return base
    except Exception as e:
        return f"Error fetching price for {ticker.upper()}: {e}"


def get_news(ticker: str, n: int = 3) -> list[dict]:
    """Returns up to n news articles as dicts with title, link, and summary."""
    try:
        t = yf.Ticker(ticker)
        raw = t.news or []
        articles = []
        for item in raw[:n]:
            content = item.get("content", {})
            title = content.get("title") or item.get("title", "No title")
            link = (
                content.get("canonicalUrl", {}).get("url")
                or item.get("link", "")
            )
            summary = content.get("summary") or item.get("summary", "")
            is_premium = bool(content.get("isPremium") or item.get("isPremium", False))
            articles.append({"title": title, "link": link, "summary": summary, "is_premium": is_premium})
        return articles
    except Exception:
        return []


def get_portfolio_summary(positions: list[dict]) -> dict:
    """Computes live valuation and P/L for a list of {ticker, shares, avg_cost} positions."""
    rows = []
    total_value = 0.0
    total_cost = 0.0
    for pos in positions:
        ticker = pos["ticker"]
        shares = pos["shares"]
        avg_cost = pos["avg_cost"]
        price = get_numeric_price(ticker)
        if price is None:
            rows.append({
                "ticker": ticker, "shares": shares, "avg_cost": avg_cost,
                "price": None, "value": None, "cost": shares * avg_cost, "pl": None, "pl_pct": None,
            })
            continue
        value = shares * price
        cost = shares * avg_cost
        pl = value - cost
        pl_pct = (pl / cost * 100) if cost else 0.0
        rows.append({
            "ticker": ticker, "shares": shares, "avg_cost": avg_cost,
            "price": price, "value": value, "cost": cost, "pl": pl, "pl_pct": pl_pct,
        })
        total_value += value
        total_cost += cost
    total_pl = total_value - total_cost
    total_pl_pct = (total_pl / total_cost * 100) if total_cost else 0.0
    return {
        "rows": rows,
        "total_value": total_value,
        "total_cost": total_cost,
        "total_pl": total_pl,
        "total_pl_pct": total_pl_pct,
    }


def _rsi(closes, period: int = 14) -> float | None:
    """Wilder's RSI, matching the standard formula used by most quote sites."""
    if len(closes) < period + 1:
        return None
    delta = closes.diff().dropna()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)
    avg_gain = gains.ewm(alpha=1 / period, adjust=False).mean().iloc[-1]
    avg_loss = losses.ewm(alpha=1 / period, adjust=False).mean().iloc[-1]
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return float(100 - (100 / (1 + rs)))


def get_technicals(ticker: str) -> str:
    """Trend/momentum/volatility snapshot. Informational context, not a buy/sell signal."""
    ticker_u = ticker.upper()
    try:
        t = yf.Ticker(ticker_u)
        hist = t.history(period="1y")
        if hist is None or hist.empty:
            return f"Not enough price history for {ticker_u}."

        closes = hist["Close"].dropna()
        if len(closes) < 15:
            return f"Not enough price history for {ticker_u}."

        # Use the same live quote as `peek` so the two commands never disagree;
        # history() closes can be adjusted and lag the live price.
        last_price = get_numeric_price(ticker_u)
        if last_price is None:
            last_price = float(closes.iloc[-1])

        sma50 = float(closes.tail(50).mean()) if len(closes) >= 50 else None
        sma200 = float(closes.tail(200).mean()) if len(closes) >= 200 else None
        week52_high = float(hist["High"].max())
        week52_low = float(hist["Low"].min())
        rsi = _rsi(closes, period=14)
        daily_returns = closes.pct_change().dropna()
        volatility = float(daily_returns.std() * (252 ** 0.5) * 100) if len(daily_returns) > 1 else None

        lines = [f"Technicals — {ticker_u}", f"Price: ${last_price:,.2f}"]

        if sma50 is not None:
            lines.append(f"50-day SMA: ${sma50:,.2f} ({'above' if last_price >= sma50 else 'below'})")
        if sma200 is not None:
            lines.append(f"200-day SMA: ${sma200:,.2f} ({'above' if last_price >= sma200 else 'below'})")
        if sma50 is not None and sma200 is not None:
            if last_price > sma50 > sma200:
                trend = "Uptrend (price > 50-day > 200-day)"
            elif last_price < sma50 < sma200:
                trend = "Downtrend (price < 50-day < 200-day)"
            else:
                trend = "Mixed / no clear trend"
            lines.append(f"Trend: {trend}")

        if rsi is not None:
            if rsi >= 70:
                rsi_note = "overbought"
            elif rsi <= 30:
                rsi_note = "oversold"
            else:
                rsi_note = "neutral"
            lines.append(f"RSI (14): {rsi:.1f} ({rsi_note})")

        lines.append(f"52-week range: ${week52_low:,.2f} - ${week52_high:,.2f}")

        if volatility is not None:
            lines.append(f"Annualized volatility: {volatility:.1f}%")

        lines.append("Not investment advice — for informational context only.")
        return "\n".join(lines)
    except Exception as e:
        return f"Error fetching technicals for {ticker_u}: {e}"


def get_analyst_recs(ticker: str) -> str:
    PERIOD_LABELS = {
        "0m": "This Month", "-1m": "1 Month Ago",
        "-2m": "2 Months Ago", "-3m": "3 Months Ago", "-4m": "4 Months Ago",
    }
    CATEGORIES = [
        ("strongBuy", "Strong Buy"), ("buy", "Buy"), ("hold", "Hold"),
        ("sell", "Sell"), ("strongSell", "Strong Sell"),
    ]
    try:
        t = yf.Ticker(ticker)
        recs = t.recommendations
        if recs is None or recs.empty: # type: ignore
            return f"No analyst recommendations found for {ticker.upper()}."

        recent = recs.tail(5) # type: ignore
        lines = [f"Analyst Recommendations — {ticker.upper()}\n"]
        current_row = None

        for i, (_, row) in enumerate(recent.iterrows()):
            period = row.get("period", "")
            label = PERIOD_LABELS.get(period, period)
            lines.append(label)
            for key, display in CATEGORIES:
                count = int(row.get(key, 0))
                lines.append(f"  {display + ':':<13}{str(count).rjust(3)}")
            lines.append("")  # blank line between months
            if i == 0:
                current_row = row

        if current_row is not None:
            counts = {key: int(current_row.get(key, 0)) for key, _ in CATEGORIES}
            max_key = max(counts, key=counts.get)
            max_val = counts[max_key]
            if max_val > 0:
                max_label = next(d for k, d in CATEGORIES if k == max_key)
                lines.append(f"This month's recommendation: {max_label} ({max_val} analysts)")

        return "\n".join(lines)
    except Exception as e:
        return f"Error fetching analyst recommendations for {ticker.upper()}: {e}"


def _format_calendar_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(_format_calendar_value(v) for v in value if v is not None)
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    return str(value)


def get_earnings_info(ticker: str) -> str:
    ticker = ticker.upper()
    try:
        t = yf.Ticker(ticker)
        calendar = t.get_calendar() or {}
        lines = [f"Earnings — {ticker}"]

        earnings_date = calendar.get("Earnings Date")
        if earnings_date:
            lines.append(f"Date: {_format_calendar_value(earnings_date)}")

        eps_avg = calendar.get("Earnings Average")
        eps_low = calendar.get("Earnings Low")
        eps_high = calendar.get("Earnings High")
        if eps_avg is not None:
            if eps_low is not None and eps_high is not None:
                lines.append(f"EPS estimate: {eps_avg} ({eps_low} - {eps_high})")
            else:
                lines.append(f"EPS estimate: {eps_avg}")

        revenue_avg = calendar.get("Revenue Average")
        revenue_low = calendar.get("Revenue Low")
        revenue_high = calendar.get("Revenue High")
        if revenue_avg is not None:
            if revenue_low is not None and revenue_high is not None:
                lines.append(f"Revenue estimate: {revenue_avg:,} ({revenue_low:,} - {revenue_high:,})")
            else:
                lines.append(f"Revenue estimate: {revenue_avg:,}")

        if len(lines) > 1:
            return "\n".join(lines)

        dates = t.get_earnings_dates(limit=4)
        if dates is None or dates.empty:  # type: ignore
            return f"No upcoming earnings date found for {ticker}."

        lines.append("Recent/upcoming dates:")
        for date, row in dates.head(4).iterrows():  # type: ignore
            date_text = _format_calendar_value(date)
            eps_estimate = row.get("EPS Estimate")
            reported_eps = row.get("Reported EPS")
            detail = []
            if eps_estimate == eps_estimate:
                detail.append(f"est EPS {eps_estimate}")
            if reported_eps == reported_eps:
                detail.append(f"reported EPS {reported_eps}")
            suffix = f" ({', '.join(detail)})" if detail else ""
            lines.append(f"- {date_text}{suffix}")
        return "\n".join(lines)
    except Exception as e:
        return f"Error fetching earnings for {ticker}: {e}"


if __name__ == "__main__":
    ticker = "AAPL"
    print("--- Price ---")
    print(get_price(ticker))

    print("\n--- News ---")
    articles = get_news(ticker, n=3)
    for a in articles:
        print(f"  {a['title']}")
        print(f"  {a['link']}")

    print("\n--- Analyst Recs ---")
    print(get_analyst_recs(ticker))
