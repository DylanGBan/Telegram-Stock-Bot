import yfinance as yf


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
            articles.append({"title": title, "link": link, "summary": summary})
        return articles
    except Exception:
        return []


def get_analyst_recs(ticker: str) -> str:
    try:
        t = yf.Ticker(ticker)
        recs = t.recommendations
        if recs is None or recs.empty:
            return f"No analyst recommendations found for {ticker.upper()}."

        recent = recs.tail(5)
        lines = [f"Analyst recommendations for {ticker.upper()}:\n"]
        for _, row in recent.iterrows():
            period = row.get("period", "")
            strong_buy = row.get("strongBuy", 0)
            buy = row.get("buy", 0)
            hold = row.get("hold", 0)
            sell = row.get("sell", 0)
            strong_sell = row.get("strongSell", 0)
            lines.append(
                f"  {period}: StrongBuy={strong_buy} Buy={buy} Hold={hold} "
                f"Sell={sell} StrongSell={strong_sell}"
            )
        return "\n".join(lines)
    except Exception as e:
        return f"Error fetching analyst recommendations for {ticker.upper()}: {e}"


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
