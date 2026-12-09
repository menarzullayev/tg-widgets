"""The update context must survive an error: the loop logs the exception after the block returned.

Decision 0008.76, the same rule as docs/standards/logging.
"""

import structlog

from tgwidgets.modules.monitoring.infrastructure.context_update import update_log_context


def test_an_error_inside_the_update_block_keeps_the_update_context() -> None:
    structlog.contextvars.clear_contextvars()
    update = {"update_id": 7, "message": {"chat": {"id": 9}, "from": {"id": 5}}}
    try:
        with update_log_context(update, handler="widget_bot.handle"):
            raise ValueError("boom")
    except ValueError:
        pass
    assert structlog.contextvars.get_contextvars()["update_id"] == 7
    structlog.contextvars.clear_contextvars()
