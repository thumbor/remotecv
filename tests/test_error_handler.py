# -*- coding: utf-8 -*-

# thumbor imaging service
# https://github.com/thumbor/thumbor/wiki

# Licensed under the MIT license:
# http://www.opensource.org/licenses/mit-license
# Copyright (c) 2026 Marcelo Jorge Vieira <metal@alucinados.com>

import logging
import os
from unittest import TestCase, mock

import sentry_sdk
from sentry_sdk.transport import Transport

from remotecv import __version__
from remotecv.error_handler import ErrorHandler


class ErrorHandlerTestCase(TestCase):
    @mock.patch("remotecv.error_handler.sentry_sdk.init")
    def test_should_not_init_sentry_without_dsn(self, init_mock):
        ErrorHandler(None)
        init_mock.assert_not_called()

    @mock.patch(
        "remotecv.error_handler.get_default_release", return_value=None
    )
    @mock.patch("remotecv.error_handler.sentry_sdk.init")
    def test_should_init_sentry_with_dsn_and_release(self, init_mock, _):
        ErrorHandler("https://key@sentry.example.com/1")
        init_mock.assert_called_once_with(
            dsn="https://key@sentry.example.com/1",
            release=f"remotecv@{__version__}",
            integrations=mock.ANY,
        )

    @mock.patch.dict(os.environ, {"SENTRY_RELEASE": "deploy-42"})
    @mock.patch("remotecv.error_handler.sentry_sdk.init")
    def test_should_keep_release_from_sentry_release_env(self, init_mock):
        ErrorHandler("https://key@sentry.example.com/1")
        init_mock.assert_called_once_with(
            dsn="https://key@sentry.example.com/1",
            release="deploy-42",
            integrations=mock.ANY,
        )

    @mock.patch.dict(os.environ, {"CIRCLE_SHA1": "abc123"})
    @mock.patch("sentry_sdk.utils.get_git_revision", return_value=None)
    @mock.patch("remotecv.error_handler.sentry_sdk.init")
    def test_should_keep_release_detected_from_platform_env(
        self, init_mock, _
    ):
        os.environ.pop("SENTRY_RELEASE", None)
        ErrorHandler("https://key@sentry.example.com/1")
        init_mock.assert_called_once_with(
            dsn="https://key@sentry.example.com/1",
            release="abc123",
            integrations=mock.ANY,
        )


class RecordingTransport(Transport):
    def __init__(self):
        super().__init__()
        self.items = []

    # sentry-sdk 1.x hands a plain error event here instead of an envelope.
    def capture_event(self, event):
        self.items.append(("event", event))

    def capture_envelope(self, envelope):
        self.items.extend(
            (item.type, item.get_event()) for item in envelope.items
        )


class ErrorHandlerLoggingTestCase(TestCase):
    def setUp(self):
        self.transport = RecordingTransport()
        init = sentry_sdk.init

        def init_with_transport(**options):
            # Without the SDK's default and auto-enabled integrations, which
            # would patch the stdlib and celery for every later test.
            init(
                transport=self.transport,
                default_integrations=False,
                auto_enabling_integrations=False,
                **options,
            )

        with mock.patch(
            "remotecv.error_handler.sentry_sdk.init",
            side_effect=init_with_transport,
        ):
            ErrorHandler("https://key@sentry.example.com/1")
        self.addCleanup(
            init, default_integrations=False, auto_enabling_integrations=False
        )

        self.logger = logging.getLogger("remotecv.tests.error_handler")
        self.logger.setLevel(logging.DEBUG)
        self.addCleanup(self.logger.setLevel, logging.NOTSET)

    def test_should_send_an_error_log_as_an_event(self):
        self.logger.error("job failed")
        sentry_sdk.flush()

        assert [
            (kind, event["logentry"]["message"])
            for kind, event in self.transport.items
        ] == [("event", "job failed")]

    def test_should_send_an_info_log_nowhere(self):
        self.logger.info("job done")
        sentry_sdk.flush()

        assert not self.transport.items

    def test_should_send_no_error_log_from_an_ignored_logger(self):
        for name in ("thumbor", "tornado.access"):
            logging.getLogger(name).error("request failed")
        sentry_sdk.flush()

        assert not self.transport.items
