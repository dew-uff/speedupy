from typing import Dict, Optional

from speedupy.execute_exp.entitites.CacheData import CacheData
from speedupy.execute_exp.services.retrieval_strategies.AbstractRetrievalStrategy import (
    AbstractRetrievalStrategy,
)
from speedupy.execute_exp.services.storages.Storage import Storage


class FunctionRetrieval(AbstractRetrievalStrategy):
    def __init__(self, storage: Storage):
        super().__init__(storage)
        self._functions_already_loaded_from_storage = []

    def get_cache_entry(
        self, func_call_hash: str, func_name=None
    ) -> Optional[CacheData]:
        return self._storage.get_cached_data_of_a_function_call(
            func_call_hash, func_name=func_name
        )

    def get_function_cache_entries(
        self, func_name: str, use_thread=False
    ) -> Dict[str, CacheData]:
        if func_name in self._functions_already_loaded_from_storage:
            return {}
        self._functions_already_loaded_from_storage.append(func_name)
        return self._storage.get_cached_data_of_a_function(
            func_name, use_isolated_connection=use_thread
        )
