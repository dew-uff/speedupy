import threading
from typing import Optional

from speedupy.execute_exp.entitites.CacheData import CacheData
from speedupy.execute_exp.services.memory_architecures.AbstractMemArch import (
    AbstractMemArch,
)
from speedupy.execute_exp.services.retrieval_strategies.AbstractRetrievalStrategy import (
    AbstractRetrievalStrategy,
)


class AbstractOneDictMemArch(AbstractMemArch):
    def __init__(
        self, retrieval_strategy: AbstractRetrievalStrategy, use_threads: bool
    ):
        super().__init__(retrieval_strategy, use_threads)
        self._DATA_DICTIONARY_SEMAPHORE = threading.Semaphore()
        self._DATA_DICTIONARY = {}
        self._thread = None  # Needed for unit testing!

    def get_initial_cache_entries(self) -> None:
        def populate_cached_data_dictionary():
            data = self._retrieval_strategy.get_initial_cache_entries(
                use_thread=self._use_threads
            )
            with self._DATA_DICTIONARY_SEMAPHORE:
                self._DATA_DICTIONARY = data

        if self._use_threads:
            self._thread = threading.Thread(target=populate_cached_data_dictionary)
            self._thread.start()
        else:
            populate_cached_data_dictionary()

    def get_cache_entry(self, func_call_hash: str, func_name=None):
        c = self._get_cache_entry_from_dict(func_call_hash)
        if c:
            return c.output

        self._get_function_entries_from_storage(func_name)
        c = self._get_cache_entry_from_dict(func_call_hash)
        if c:
            return c.output

        self._get_cache_entry_from_storage(func_call_hash, func_name)
        c = self._get_cache_entry_from_dict(func_call_hash)
        if c:
            return c.output

    def _get_cache_entry_from_dict(self, func_call_hash: str) -> Optional[CacheData]:
        return self._DATA_DICTIONARY.get(func_call_hash)

    def _get_function_entries_from_storage(self, func_name: str) -> None:
        def update_DATA_DICTIONARY():
            data = self._retrieval_strategy.get_function_cache_entries(
                func_name, use_thread=self._use_threads
            )
            with self._DATA_DICTIONARY_SEMAPHORE:
                self._DATA_DICTIONARY.update(data)

        if self._use_threads:
            self._thread = threading.Thread(target=update_DATA_DICTIONARY)
            self._thread.start()
        else:
            update_DATA_DICTIONARY()

    def _get_cache_entry_from_storage(
        self, func_call_hash: str, func_name=None
    ) -> None:
        c = self._retrieval_strategy.get_cache_entry(func_call_hash, func_name)
        if c:
            self._DATA_DICTIONARY[c.function_call_hash] = c

    def create_cache_entry(
        self, func_call_hash: str, func_return, func_name=None
    ) -> None:
        pass  # Implemented by each subclass!

    def save_new_cache_entries(self):
        pass  # Implemented by each subclass!
