import asyncio

import pytest
from unittest.mock import AsyncMock, patch

from telegram.error import TelegramError


def async_run(coro):
    return asyncio.run(coro)


@patch("broadcast.database.get_all_users", return_value=[1, 2, 3])
@patch("broadcast.Bot")
def test_broadcast_sends_to_all_users(mock_bot_cls, mock_users, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    mock_bot = mock_bot_cls.return_value
    mock_bot.send_message = AsyncMock()

    from broadcast import broadcast
    async_run(broadcast("Hello"))

    assert mock_bot.send_message.await_count == 3
    mock_bot.send_message.assert_any_await(chat_id=1, text="Hello")


@patch("broadcast.database.get_all_users", return_value=[])
@patch("broadcast.Bot")
def test_broadcast_no_users_does_nothing(mock_bot_cls, mock_users, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    mock_bot = mock_bot_cls.return_value
    mock_bot.send_message = AsyncMock()

    from broadcast import broadcast
    async_run(broadcast("Hello"))

    mock_bot.send_message.assert_not_awaited()


@patch("broadcast.database.get_all_users", return_value=[1, 2])
@patch("broadcast.Bot")
def test_broadcast_continues_after_one_failure(mock_bot_cls, mock_users, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    mock_bot = mock_bot_cls.return_value
    mock_bot.send_message = AsyncMock(side_effect=[TelegramError("blocked"), None])

    from broadcast import broadcast
    async_run(broadcast("Hello"))  # should not raise

    assert mock_bot.send_message.await_count == 2


def test_broadcast_requires_token(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)

    from broadcast import broadcast
    with pytest.raises(RuntimeError):
        async_run(broadcast("Hello"))


@patch("broadcast.Bot")
def test_notify_owner_sends_only_to_owner_id(mock_bot_cls, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    mock_bot = mock_bot_cls.return_value
    mock_bot.send_message = AsyncMock()

    import broadcast
    result = async_run(broadcast.notify_owner("Weekly report"))

    assert result is True
    mock_bot.send_message.assert_awaited_once_with(chat_id=broadcast.OWNER_USER_ID, text="Weekly report")


@patch("broadcast.Bot")
def test_notify_owner_returns_false_on_failure(mock_bot_cls, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    mock_bot = mock_bot_cls.return_value
    mock_bot.send_message = AsyncMock(side_effect=TelegramError("blocked"))

    import broadcast
    result = async_run(broadcast.notify_owner("Weekly report"))

    assert result is False


def test_notify_owner_requires_token(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)

    from broadcast import notify_owner
    with pytest.raises(RuntimeError):
        async_run(notify_owner("Hello"))
