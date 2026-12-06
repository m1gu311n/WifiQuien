import struct
import unittest

from wifiquien import names


def _ptr_response(query: bytes, target: str) -> bytes:
    txid = struct.unpack("!H", query[:2])[0]
    question = query[12:]
    header = struct.pack("!HHHHHH", txid, 0x8400, 1, 1, 0, 0)
    rdata = names._encode_name(target)
    answer = b"\xc0\x0c" + struct.pack("!HHIH", 12, 1, 120, len(rdata)) + rdata
    return header + question + answer


def _nbstat_response(entries: list[tuple[str, int, int]]) -> bytes:
    header = struct.pack("!HHHHHH", 1, 0x8400, 0, 1, 0, 0)
    body = names._NB_WILDCARD + struct.pack("!HHIH", 0x21, 1, 0, 1 + 18 * len(entries))
    body += bytes([len(entries)])
    for name, suffix, flags in entries:
        body += name.encode().ljust(15) + bytes([suffix]) + struct.pack("!H", flags)
    return header + body


class NameTests(unittest.TestCase):
    def test_ptr_roundtrip_strips_local(self):
        q = names.build_ptr_query("192.168.1.20", 0x1234)
        self.assertIn(b"\x0220\x011\x03168\x03192\x07in-addr\x04arpa\x00", q)
        resp = _ptr_response(q, "iPhone-de-Lucia.local")
        self.assertEqual(names.parse_ptr_response(resp), "iPhone-de-Lucia")

    def test_ptr_ignores_queries(self):
        self.assertIsNone(names.parse_ptr_response(names.build_ptr_query("10.0.0.1", 1)))

    def test_nbstat_picks_unique_workstation_name(self):
        resp = _nbstat_response([("WORKGROUP", 0x00, 0x8400), ("PC-SALON", 0x00, 0x0400), ("PC-SALON", 0x20, 0x0400)])
        self.assertEqual(names.parse_nbstat_response(resp), "PC-SALON")

    def test_clean_name(self):
        self.assertEqual(names.clean_name("nas.lan."), "nas")
        self.assertIsNone(names.clean_name(".local"))


if __name__ == "__main__":
    unittest.main()
