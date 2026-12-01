import os

from speedupy.SingletonMeta import SingletonMeta


class Constants(metaclass=SingletonMeta):
    def __init__(self):
        self.FOLDER_NAME = ".speedupy"
        self.CACHE_FOLDER_NAME = os.path.join(self.FOLDER_NAME, "cache")
        self.DB_PATH = os.path.join(self.FOLDER_NAME, "speedupy.db")
        self.EXP_FUNCTIONS_FILENAME = os.path.join(
            self.FOLDER_NAME, "functions_speedupy.json"
        )
        # The execution mode setup ran in; execution reads it (issue #118).
        self.EXP_SETUP_MODE_FILENAME = os.path.join(self.FOLDER_NAME, "setup_mode.json")
