import unittest
from unittest.mock import Mock, patch

from speedupy.entities.RedisDatabase import RedisDatabase
from speedupy.SingletonMeta import SingletonMeta


class TestSetGroupOfKeyValuePairs(unittest.TestCase):
    def setUp(self):
        # RedisDatabase() is built under a mocked client. Start from no instance, so
        # that a real one made by an earlier test is not reused, and put the
        # instances back afterwards, so that the mock does not stay.
        patcher = patch.dict(SingletonMeta._instances)
        patcher.start()
        self.addCleanup(patcher.stop)
        SingletonMeta._instances.pop(RedisDatabase, None)

    @patch("speedupy.entities.RedisDatabase.redis.Redis")
    def test_set_group_of_key_value_pairs_when_data_requires_multiple_pipelines_to_be_saved(
        self, mock_redis
    ):
        value_512mb = b"x" * int(512 * 1024 * 1024)
        data = {"k1": value_512mb, "k2": value_512mb, "k3": value_512mb}

        pipeline1 = Mock()
        pipeline2 = Mock()

        database = RedisDatabase()
        database.client.pipeline.side_effect = [pipeline1, pipeline2]

        database.set_group_of_key_value_pairs(data)

        self.assertEqual(database.client.pipeline.call_count, 2)

        self.assertEqual(pipeline1.set.call_count, 2)
        pipeline1.set.assert_any_call("k1", value_512mb)
        pipeline1.set.assert_any_call("k2", value_512mb)
        pipeline1.execute.assert_called_once()

        pipeline2.set.assert_called_once_with("k3", value_512mb)
        pipeline2.execute.assert_called_once()
