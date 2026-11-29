import hashlib
import json
import unittest
from unittest.mock import Mock, patch

from speedupy.execute_exp.services.hashes.MD5Hash import MD5Hash


class TestMD5Hash(unittest.TestCase):
    def setUp(self):
        self.serializer = Mock()
        self.hash = MD5Hash(self.serializer)

    def test_get_id_with_source_args_and_kwargs(self):
        fun_args = [-1.227, 0]
        fun_kwargs = {"z": -12.5}
        fun_source = 'print("Testando!")\ninput("...")\nreturn x + y / -z'

        self.serializer.to_canonical = Mock(side_effect=[fun_args, fun_kwargs])

        result = self.hash.get_id(fun_source, fun_args=fun_args, fun_kwargs=fun_kwargs)

        data = json.dumps(
            {"args": fun_args, "kwargs": fun_kwargs, "source": fun_source},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        expected_result = hashlib.md5(data).hexdigest()

        self.assertEqual(result, expected_result)

    def test_get_id_declares_md5_as_not_used_for_security(self):
        # A FIPS-mode OpenSSL refuses md5 unless the caller says that the digest
        # is not a security one.
        real_md5 = hashlib.md5

        def fips_md5(data=b"", *, usedforsecurity=True):
            if usedforsecurity:
                raise ValueError("md5 is disabled for security use")
            return real_md5(data, usedforsecurity=False)

        with patch("hashlib.md5", fips_md5):
            result = self.hash._hash(b"speedupy")

        self.assertEqual(result, "3c8d649fb4d24bbf7638b11bf4f000ca")


if __name__ == "__main__":
    unittest.main()
