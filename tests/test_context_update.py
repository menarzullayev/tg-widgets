"""Raw Bot API updates bind numeric ids inside the handler only (0008.76)."""

import structlog

from tgwidgets.modules.monitoring.infrastructure.context_update import update_log_context


def test_update_ids_are_bound_inside_the_block_only() -> None:
    update = {
        "update_id": 5,
        "message": {
            "message_id": 1,
            "chat": {"id": 9},
            "from": {"id": 7, "username": "not-logged"},
        },
    }
    with update_log_context(update, handler="widget_bot.handle"):
        bound = structlog.contextvars.get_contextvars()
    assert bound == {
        "update_id": 5,
        "event_type": "message",
        "user_id": 7,
        "chat_id": 9,
        "handler": "widget_bot.handle",
    }
    assert "username" not in bound
    assert structlog.contextvars.get_contextvars() == {}
