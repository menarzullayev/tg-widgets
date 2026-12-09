"""Bind the update context for bots that handle raw Bot API updates (dicts) themselves (decision
0008.76).

    with update_log_context(raw_update, handler="dacha.on_update"):
        await handle(raw_update)

Accepts a Bot API update dict ({"update_id": ..., "message": {...}}) or any object with the same
attribute
names. Only numeric ids are bound: never username, phone or message text.
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

import structlog

# Update fields that carry the acting user and, directly or through a message, the chat.
_EVENT_KEYS = (
    "message",
    "edited_message",
    "channel_post",
    "edited_channel_post",
    "business_message",
    "callback_query",
    "inline_query",
    "chosen_inline_result",
    "shipping_query",
    "pre_checkout_query",
    "my_chat_member",
    "chat_member",
    "chat_join_request",
    "message_reaction",
    "poll_answer",
)


def _get(obj: Any, key: str) -> Any:
    return obj.get(key) if isinstance(obj, Mapping) else getattr(obj, key, None)


def _id(obj: Any) -> int | None:
    value = _get(obj, "id") if obj is not None else None
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def update_ids(update: Any) -> dict[str, Any]:
    """update_id, event_type, user_id and chat_id of a raw update (missing ones are None)."""
    event_type, event = next(
        ((k, _get(update, k)) for k in _EVENT_KEYS if _get(update, k) is not None), (None, None)
    )
    user = None
    chat = None
    if event is not None:
        user = _get(event, "from") or _get(event, "from_user") or _get(event, "user")
        chat = _get(event, "chat") or _get(_get(event, "message"), "chat")
    update_id = _get(update, "update_id")
    return {
        "update_id": update_id
        if isinstance(update_id, int) and not isinstance(update_id, bool)
        else None,
        "event_type": event_type,
        "user_id": _id(user),
        "chat_id": _id(chat),
    }


@contextmanager
def update_log_context(update: Any, *, handler: str | None = None) -> Iterator[dict[str, Any]]:
    """Clean context with the update's ids (and the handler name) for the duration of the block."""
    ids = update_ids(update)
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(**ids, **({"handler": handler} if handler else {}))
    yield ids
    # On an error the context stays: the framework logs the exception after this frame, and the
    # next update or request starts clean.
    structlog.contextvars.clear_contextvars()
