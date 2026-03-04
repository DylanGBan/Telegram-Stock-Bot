import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

_client = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    return _client


def summarize_news(ticker: str, articles: list[dict]) -> str:
    """
    Takes a list of news article dicts (title, summary, link) and returns
    an AI-generated summary with a sentiment prediction.
    """
    if not articles:
        return f"No recent news found for {ticker.upper()}."

    articles_text = ""
    for i, a in enumerate(articles, 1):
        articles_text += f"{i}. {a['title']}\n"
        if a.get("summary"):
            articles_text += f"   {a['summary']}\n"

    prompt = (
        f"Here are recent news headlines about the stock {ticker.upper()}:\n\n"
        f"{articles_text}\n"
        "Please provide:\n"
        "1. A 2-3 sentence summary of the overall news narrative.\n"
        "2. A sentiment prediction on a new line in exactly this format:\n"
        "   Sentiment: Positive / Neutral / Negative\n"
        "Keep the response concise and suitable for a Telegram message."
    )

    try:
        client = _get_client()
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=300,
        )
        content = response.choices[0].message.content or ""
        return content.strip()
    except Exception as e:
        return f"AI summary unavailable: {e}"
