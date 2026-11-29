import unittest
from typing import Dict

from speedupy.entities.MySQLDatabase import MySQLDatabase
from speedupy.execute_exp.entitites.CacheData import CacheData
from speedupy.execute_exp.services.serializers.Serializer import Serializer
from speedupy.execute_exp.services.storages.MySQLStorage import MySQLStorage
from speedupy.execute_exp.services.storages.Storage import Storage
from test_execute_exp.test_services.test_storages.AbstractStorageTest import (
    AbstractStorageTest,
)


class TestMySQLStorage(AbstractStorageTest, unittest.TestCase):
    def setUp(self):
        # MySQLDatabase reads max_allowed_packet only when `USE speedupy` succeeds,
        # so the database must exist before the instance the test uses is built.
        # Whether an earlier test dropped it must not matter.
        bootstrap = MySQLDatabase()
        bootstrap.create_database()
        bootstrap.close_connection()
        self.database = MySQLDatabase()
        self.database.create_database()
        super().setUp()

    def tearDown(self):
        self.database.close_connection()
        super().tearDown()

    def create_instance(self, serializer: Serializer) -> Storage:
        mysql = MySQLStorage(serializer)
        mysql.db_connection = self.database
        return mysql

    def assert_storage_is_empty(self):
        resp = self.database.select("SELECT COUNT(*) FROM CACHE")
        self.assertEqual(resp[0][0], 0)

    def assert_cached_data(self, expected_data: Dict[str, CacheData]):
        sql = "SELECT func_call_hash, func_output, func_name FROM CACHE"
        resp = self.database.select(sql)
        data_gotten = {}
        for row in resp:
            fc_hash, fc_output, fc_name = row
            data_gotten[fc_hash] = CacheData(
                fc_hash, self.serializer.loads(fc_output), func_name=fc_name
            )
        self.assert_data_gotten_is_correct(data_gotten, expected_data)

    def manually_cache_a_record(self, func_hash, func_return, func_name=None, **kwargs):
        """Inserts a test record directly into the MySQL database."""
        if func_name:
            sql_stmt = "INSERT INTO CACHE(func_call_hash, func_output, func_name) VALUES (%s, %s, %s)"
            sql_params = (func_hash, self.serializer.dumps(func_return), func_name)
        else:
            sql_stmt = "INSERT INTO CACHE(func_call_hash, func_output) VALUES (%s, %s)"
            sql_params = (func_hash, self.serializer.dumps(func_return))

        self.database.cursor.execute(sql_stmt, sql_params)
