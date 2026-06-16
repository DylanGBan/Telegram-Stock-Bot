def test_visible_command_menu_only_contains_one_tap_commands():
    from bot import BOT_COMMANDS

    visible = {command.command for command in BOT_COMMANDS}
    assert "menu" in visible
    assert "portfolio" in visible
    assert "settings" in visible

    for needs_input in {
        "peek",
        "add",
        "delete",
        "recentnews",
        "earnings",
        "insight",
        "alert",
        "clearalert",
        "settime",
        "settz",
    }:
        assert needs_input not in visible


def test_supported_commands_still_accept_manually_typed_arguments():
    from bot import SUPPORTED_COMMANDS

    for command in ["peek", "add", "recentnews", "earnings", "alert", "settime", "settz"]:
        assert command in SUPPORTED_COMMANDS
