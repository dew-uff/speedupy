import inspect
import os
import pickle
import unittest
import warnings
from pathlib import Path
from typing import Dict
from unittest.mock import Mock

from speedupy.constants import Constants
from speedupy.execute_exp.entitites.CacheData import CacheData
from speedupy.execute_exp.services.serializers.Serializer import Serializer
from speedupy.execute_exp.services.storages.FileSystemStorage import FileSystemStorage
from speedupy.execute_exp.services.storages.Storage import Storage
from test_execute_exp.test_services.test_storages.AbstractStorageTest import (
    AbstractStorageTest,
)


class TestFileSystemStorage(AbstractStorageTest, unittest.TestCase):
    def create_instance(self, serializer: Serializer) -> Storage:
        os.makedirs(Constants().CACHE_FOLDER_NAME)
        storage = FileSystemStorage(serializer)
        storage.CACHE_FOLDER_NAME = Constants().CACHE_FOLDER_NAME
        return storage

    def assert_storage_is_empty(self):
        self.assertListEqual(os.listdir(Constants().CACHE_FOLDER_NAME), [])

    def assert_cached_data(self, expected_data: Dict[str, CacheData]):
        data_gotten = {}
        content = os.listdir(Constants().CACHE_FOLDER_NAME)

        if len(content) == 0 and len(expected_data) == 0:
            return

        if os.path.isdir(os.path.join(Constants().CACHE_FOLDER_NAME, content[0])):
            for folder in content:
                files = os.listdir(os.path.join(Constants().CACHE_FOLDER_NAME, folder))
                for filename in files:
                    file_path = os.path.join(
                        Constants().CACHE_FOLDER_NAME, folder, filename
                    )
                    with open(file_path, "rb") as f:
                        output = self.serializer.load(f)
                    data_gotten[filename] = CacheData(filename, output, folder)
        else:
            for filename in content:
                file_path = os.path.join(Constants().CACHE_FOLDER_NAME, filename)
                with open(file_path, "rb") as f:
                    output = self.serializer.load(f)
                data_gotten[filename] = CacheData(filename, output)

        self.assert_data_gotten_is_correct(data_gotten, expected_data)

    def manually_cache_a_record(self, func_hash, func_return, func_name=None, **kwargs):
        folder_path = Constants().CACHE_FOLDER_NAME
        if func_name:
            folder_path = os.path.join(folder_path, func_name)
            os.makedirs(folder_path, exist_ok=True)
        file_path = os.path.join(folder_path, func_hash)
        with open(file_path, "wb") as f:
            self.serializer.dump(func_return, f)

    def test_get_cached_data_of_a_function_keeps_what_was_read_before_an_unreadable_file(
        self,
    ):
        self.manually_cache_a_record("func_call_hash1", 1, func_name="f1")
        self.manually_cache_a_record("func_call_hash2", 2, func_name="f1")
        # The first file read is fine, the second one is not, whatever the order.
        self.serializer.deserialize_from_file = Mock(
            side_effect=[1, pickle.UnpicklingError("truncated file")]
        )

        data = self.storage.get_cached_data_of_a_function("f1")

        self.assertEqual([entry.output for entry in data.values()], [1])


class TestFileSystemStorageSource(unittest.TestCase):
    def test_the_module_compiles_without_warnings(self):
        # Python 3.14 and later warn of a return inside finally (#172).
        path = Path(inspect.getfile(FileSystemStorage))
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            compile(path.read_bytes(), str(path), "exec")
