import os
import pytest
from unittest.mock import MagicMock, patch


@pytest.fixture(autouse=True)
def reset_client(monkeypatch):
    """Reset the singleton client before each test."""
    import ai_utils
    monkeypatch.setattr(ai_utils, "_client", None)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")


def _make_mock_response(content: str | None):
    choice = MagicMock()
    choice.message.content = content
    response = MagicMock()
    response.choices = [choice]
    return response


@patch("ai_utils.OpenAI")
def test_summarize_news_returns_ai_response(mock_openai_cls):
    mock_client = MagicMock()
    mock_openai_cls.return_value = mock_client
    mock_client.chat.completions.create.return_value = _make_mock_response(
        "Strong earnings.\nSentiment: Positive"
    )

    from ai_utils import summarize_news
    result = summarize_news("AAPL", [{"title": "AAPL hits record", "summary": "Great", "link": ""}])
    assert "Strong earnings" in result
    assert "Sentiment: Positive" in result


@patch("ai_utils.OpenAI")
def test_summarize_news_empty_articles(mock_openai_cls):
    from ai_utils import summarize_news
    result = summarize_news("AAPL", [])
    assert "No recent news found" in result
    mock_openai_cls.assert_not_called()


@patch("ai_utils.OpenAI")
def test_summarize_news_none_content_does_not_crash(mock_openai_cls):
    mock_client = MagicMock()
    mock_openai_cls.return_value = mock_client
    mock_client.chat.completions.create.return_value = _make_mock_response(None)

    from ai_utils import summarize_news
    result = summarize_news("AAPL", [{"title": "Headline", "summary": "", "link": ""}])
    assert result == ""


@patch("ai_utils.OpenAI")
def test_summarize_news_handles_api_exception(mock_openai_cls):
    mock_client = MagicMock()
    mock_openai_cls.return_value = mock_client
    mock_client.chat.completions.create.side_effect = Exception("rate limit")

    from ai_utils import summarize_news
    result = summarize_news("AAPL", [{"title": "Headline", "summary": "", "link": ""}])
    assert "AI summary unavailable" in result
