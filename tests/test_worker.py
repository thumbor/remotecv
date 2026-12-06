#!/usr/bin/python
# -*- coding: utf-8 -*-

from unittest import TestCase, mock

from click.testing import CliRunner

from remotecv import worker
from remotecv.http_loader import DEFAULT_USER_AGENT
from remotecv.unique_queue import UniqueWorker
from remotecv.utils import config, redis_client


@mock.patch("remotecv.worker.start_pyres_worker")
@mock.patch("remotecv.worker.start_celery_worker")
@mock.patch("remotecv.worker.start_http_server")
class UniqueQueueTestCase(TestCase):
    def setUp(self):
        self.runner = CliRunner()

    def test_should_start_pyres_worker(
        self, http_mock, celery_mock, pyres_mock
    ):
        result = self.runner.invoke(worker.main)
        assert result.exit_code == 0
        pyres_mock.assert_called_once()
        celery_mock.assert_not_called()
        http_mock.assert_not_called()

    def test_should_start_celery_worker(
        self, http_mock, celery_mock, pyres_mock
    ):
        result = self.runner.invoke(worker.main, ["-b", "celery"])
        assert result.exit_code == 0
        pyres_mock.assert_not_called()
        celery_mock.assert_called_once()
        http_mock.assert_not_called()

    def test_should_refuse_negative_timeout(
        self, http_mock, celery_mock, pyres_mock
    ):
        result = self.runner.invoke(
            worker.main, ["-b", "celery", "--timeout", "-1"]
        )
        assert result.exit_code == 2
        celery_mock.assert_not_called()
        pyres_mock.assert_not_called()
        http_mock.assert_not_called()

    def test_should_start_healthcheck(
        self, http_mock, celery_mock, pyres_mock
    ):
        result = self.runner.invoke(worker.main, ["--with-healthcheck"])
        assert result.exit_code == 0
        pyres_mock.assert_called_once()
        celery_mock.assert_not_called()
        http_mock.assert_called_once()

    def test_should_refuse_negative_max_image_pixels(
        self, http_mock, celery_mock, pyres_mock
    ):
        result = self.runner.invoke(worker.main, ["--max-image-pixels=-1"])
        assert result.exit_code == 2
        pyres_mock.assert_not_called()
        celery_mock.assert_not_called()
        http_mock.assert_not_called()

    def test_should_refuse_invalid_loader_timeout(
        self, http_mock, celery_mock, pyres_mock
    ):
        for value in ("0", "-1", "nan", "inf", "1e400"):
            result = self.runner.invoke(
                worker.main, ["--loader-timeout", value]
            )
            assert result.exit_code == 2
        pyres_mock.assert_not_called()
        celery_mock.assert_not_called()
        http_mock.assert_not_called()

    def test_should_refuse_negative_loader_max_body_size(
        self, http_mock, celery_mock, pyres_mock
    ):
        result = self.runner.invoke(
            worker.main, ["--loader-max-body-size", "-1"]
        )
        assert result.exit_code == 2
        pyres_mock.assert_not_called()
        celery_mock.assert_not_called()
        http_mock.assert_not_called()

    def test_should_send_remotecv_user_agent_by_default(self, *_mocks):
        self.runner.invoke(worker.main)

        assert config.loader_user_agent == DEFAULT_USER_AGENT

    def test_should_read_loader_user_agent_from_env(self, *_mocks):
        self.runner.invoke(
            worker.main, env={"IMAGE_LOADER_USER_AGENT": "Thumbor/7.8.0"}
        )

        assert config.loader_user_agent == "Thumbor/7.8.0"

    def test_should_refuse_invalid_loader_user_agent(
        self, http_mock, celery_mock, pyres_mock
    ):
        for value in ("", "a\r\nX-Injected: 1", "a\tb", "caf\u00e9"):
            result = self.runner.invoke(
                worker.main, ["--loader-user-agent", value]
            )
            assert result.exit_code == 2
        pyres_mock.assert_not_called()
        celery_mock.assert_not_called()
        http_mock.assert_not_called()

    def test_should_bind_healthcheck_to_all_interfaces_by_default(
        self, *_mocks
    ):
        self.runner.invoke(worker.main, ["--with-healthcheck"])

        assert config.server_host == "0.0.0.0"

    def test_should_read_healthcheck_host_from_option(self, *_mocks):
        self.runner.invoke(worker.main, ["--server-host", "2001:db8::1"])

        assert config.server_host == "2001:db8::1"

    def test_should_read_healthcheck_host_from_environment(self, *_mocks):
        self.runner.invoke(worker.main, env={"HTTP_SERVER_HOST": "192.0.2.1"})

        assert config.server_host == "192.0.2.1"

    def test_should_refuse_invalid_socket_timeout(
        self, http_mock, celery_mock, pyres_mock
    ):
        for value in ("0", "-1", "nan", "inf", "1e400"):
            result = self.runner.invoke(
                worker.main, ["-b", "celery", "--socket-timeout", value]
            )
            assert result.exit_code == 2
            assert "--socket-timeout" in result.output
        pyres_mock.assert_not_called()
        celery_mock.assert_not_called()
        http_mock.assert_not_called()

    def test_should_refuse_socket_timeout_within_the_pyres_poll(
        self, http_mock, celery_mock, pyres_mock
    ):
        for value in ("5", "0.5"):
            result = self.runner.invoke(
                worker.main, ["--socket-timeout", value]
            )
            assert result.exit_code == 2
            assert "--socket-timeout" in result.output
        pyres_mock.assert_not_called()
        celery_mock.assert_not_called()
        http_mock.assert_not_called()

    def test_should_name_the_variable_when_refusing_pyres_socket_timeout(
        self, http_mock, celery_mock, pyres_mock
    ):
        result = self.runner.invoke(
            worker.main, env={"REDIS_SENTINEL_SOCKET_TIMEOUT": "3"}
        )
        assert result.exit_code == 2
        assert "(env var: 'REDIS_SENTINEL_SOCKET_TIMEOUT')" in result.output
        pyres_mock.assert_not_called()
        celery_mock.assert_not_called()
        http_mock.assert_not_called()

    def test_should_accept_socket_timeout_above_the_pyres_poll(
        self, _http_mock, celery_mock, pyres_mock
    ):
        result = self.runner.invoke(worker.main, ["--socket-timeout", "5.5"])
        assert result.exit_code == 0
        assert config.redis_sentinel_socket_timeout == 5.5
        pyres_mock.assert_called_once()
        celery_mock.assert_not_called()

    def test_should_accept_short_socket_timeout_on_celery(
        self, _http_mock, celery_mock, pyres_mock
    ):
        result = self.runner.invoke(
            worker.main, ["-b", "celery", "--socket-timeout", "1"]
        )
        assert result.exit_code == 0
        assert config.redis_sentinel_socket_timeout == 1.0
        celery_mock.assert_called_once()
        pyres_mock.assert_not_called()

    def test_should_outlast_an_idle_poll_with_the_default_options(
        self, *_mocks
    ):
        result = self.runner.invoke(worker.main)
        assert result.exit_code == 0
        idle_worker = UniqueWorker(queues=["IdlePoll"], server=redis_client())

        # A shorter wait would end before redis-py's default socket timeout
        # and pass with any client.
        assert idle_worker.reserve(worker.PYRES_POLL_INTERVAL) is None


class PyresWorkerTestCase(TestCase):
    @mock.patch("remotecv.worker.redis_client")
    @mock.patch("remotecv.unique_queue.UniqueWorker")
    def test_should_poll_at_the_interval_the_socket_timeout_exceeds(
        self, unique_worker, _redis_client
    ):
        config.timeout = None

        worker.start_pyres_worker()

        unique_worker.return_value.work.assert_called_once_with(
            interval=worker.PYRES_POLL_INTERVAL
        )
