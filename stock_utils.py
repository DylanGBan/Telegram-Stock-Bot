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
        price = t.fast_info.last_price
        if price is None:
            return f"Could not find a price for {ticker.upper()}. Is the ticker correct?"
        return f"{ticker.upper()}: ${price:,.2f}"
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
