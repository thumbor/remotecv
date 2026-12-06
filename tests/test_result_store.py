#!/usr/bin/python
# -*- coding: utf-8 -*-


import json
import time
from unittest import mock

from thumbor.testing import TestCase
from tornado.testing import gen_test

from remotecv.result_store.redis_store import ResultStore
from remotecv.utils import config, context, redis_client


class RedisStorageTestCase(TestCase):
    @gen_test
    async def test_should_be_none_when_not_available(self):
        config.redis_host = "localhost"
        config.redis_port = 6379
        config.redis_database = 0
        config.redis_password = None
        config.redis_mode = "single_node"
        config.redis_sentinel_socket_timeout = 10.0
        config.redis_key_expire_time = 2
        points = [[0, 1, 2, 3], [0, 2, 3, 4]]
        client = redis_client()
        result_store = ResultStore(config)

        value = client.get("thumbor-detector-key")
        assert value is None

        result_store.store("key", points)

        value = client.get("thumbor-detector-key")
        points_serialized = json.dumps(
            [
                {
                    "x": 1.0,
                    "y": 2.5,
                    "height": 2,
                    "width": 3,
                    "origin": "",
                    "z": 6,
                },
                {
                    "x": 1.5,
                    "y": 4.0,
                    "height": 3,
                    "width": 4,
                    "origin": "",
                    "z": 12,
                },
            ]
        )

        assert value == points_serialized.encode()

        time.sleep(3)

        value = client.get("thumbor-detector-key")
        assert value is None

    def test_should_send_store_metrics(self):
        config.redis_key_expire_time = 2
        result_store = ResultStore(config)
        points = [[0, 1, 2, 3], [0, 2, 3, 4]]

        context.metrics = mock.Mock()
        result_store.store("key", points)

        context.metrics.timing.assert_called_once_with(
            "worker.store_points.time", mock.ANY
        )
