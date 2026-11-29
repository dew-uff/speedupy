import random
import unittest

from speedupy.execute_exp.entitites.CacheData import CacheData
from test_execute_exp.test_services.test_memory_architectures.AbstractOneDictMemArchTest import (
    AbstractOneDictMemArchTest,
)


class AbstractTwoDictMemArchTest(AbstractOneDictMemArchTest):
    def test_get_new_cache_entries_size(self):
        # The pickle holds the class path speedupy.execute_exp.entitites.CacheData
        # once, so the sizes follow the package layout (#176: 9 bytes more).
        self.mem_arch._NEW_DATA_DICTIONARY, expected_size = random.choice(
            [
                [{}, 5],
                [{"fc_hash": CacheData("fc_hash", 10, "func")}, 197],
                [{"fc_hash2": CacheData("fc_hash2", False, None)}, 191],
            ]
        )

        size = self.mem_arch.get_new_cache_entries_size()

        self.assertEqual(size, expected_size)


if __name__ == "__main__":
    unittest.main()
