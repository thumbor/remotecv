import logging
from inspect import signature

import sentry_sdk
from sentry_sdk.integrations import logging as sentry_logging
from sentry_sdk.integrations.logging import LoggingIntegration
from sentry_sdk.utils import get_default_release

from remotecv import __version__


def logging_integration():
    # pyres job failures reach Sentry only as error logs. sentry-sdk 3 stopped
    # turning those into events unless asked to, and its `level` sends every
    # log at or above it to Sentry Logs, while older releases use `level` for
    # breadcrumbs, which 3 moved to `breadcrumb_level`.
    if "breadcrumb_level" in signature(LoggingIntegration).parameters:
        return LoggingIntegration(level=None, event_level=logging.ERROR)
    return LoggingIntegration(event_level=logging.ERROR)


def ignore_logger_for_events(name):
    # sentry-sdk 3 gave this job its own name: its ignore_logger only keeps a
    # logger out of Sentry Logs.
    ignore = getattr(
        sentry_logging,
        "ignore_logger_for_events",
        sentry_logging.ignore_logger,
    )
    ignore(name)


class ErrorHandler:
    def __init__(self, sentry_url):
        if not sentry_url:
            return

        # Logging integration will create duplicates if below not ignored
        ignore_logger_for_events("thumbor")
        ignore_logger_for_events("tornado.access")

        release = get_default_release() or f"remotecv@{__version__}"
        sentry_sdk.init(
            dsn=sentry_url,
            release=release,
            integrations=[logging_integration()],
        )
