"""F20 on the Host side, without Zephyr: why something failed or may mislead, also as a kind that the page can translate."""

import sys
import unittest

from host_cli import HOST_DIR, Backend
from test_f02_host import BEAT, HELLO, OTHER_BUILD, elf
from test_f08_host import ServeTest, result

sys.path.insert(0, str(HOST_DIR))

from zri.elf import ElfError, OtherBuild, function_names  # noqa: E402
from zri.reason import KINDS, Reason, reason_of  # noqa: E402
from zri.result_file import ResultFileError, from_json  # noqa: E402


class ReasonTest(unittest.TestCase):
    def test_f20_9_a_reason_is_its_english_text(self):
        reason = Reason("there is no connection to the Target", "not_connected")
        error = ConnectionError(reason)
        self.assertEqual((str(error), reason_of(error)), (reason, reason))
        self.assertEqual(reason_of(error).code, {"kind": "not_connected", "values": {}})
        self.assertIsNone(reason_of(OSError(5, "broken")).code)

    def test_f20_9_values_must_be_those_of_the_kind(self):
        self.assertIn("no_answer", KINDS)
        with self.assertRaises(AssertionError):
            Reason("no answer", "no_answer", host="192.0.2.1")

    def test_f20_9_elf_and_result_files(self):
        for data, kind in ((b"text", "elf_not_elf"), (b"\x7fELF\3\1", "elf_unsupported_layout")):
            with self.assertRaises(ElfError) as raised:
                function_names(data)
            self.assertEqual(reason_of(raised.exception).kind, kind)
        self.assertEqual(reason_of(OtherBuild()).kind, "elf_other_build")
        for data, kind in (
            (b"{", "result_not_json"),
            (b"[]", "result_not_object"),
            (b'{"format": 9}', "result_format"),
            (b'{"format": 1}', "result_damaged"),
        ):
            with self.subTest(kind), self.assertRaises(ResultFileError) as raised:
                from_json(data)
            self.assertEqual(reason_of(raised.exception).kind, kind)


class ReasonApiTest(ServeTest):
    def test_f20_9_without_a_target(self):
        backend = Backend(self, self.port, target=None)
        status, answer = backend.get("threads")
        self.assertEqual(status, 503)
        self.assertEqual(answer["error"], "no target has been chosen")
        self.assertEqual(answer["error_reason"], {"kind": "no_target_chosen", "values": {}})
        status, answer = backend.post("target", {"host": "a b"})
        self.assertEqual((status, answer["error_reason"]["kind"]), (400, "host_invalid"))

    def test_f20_9_no_connection(self):
        self.server.close()
        backend = Backend(self, self.port)
        target = backend.wait_for("target", lambda target: target["error"])
        reason = target["error_reason"]
        self.assertEqual(reason["kind"], "connection_refused")
        self.assertEqual((reason["values"]["host"], reason["values"]["port"]), ("127.0.0.1", self.port))
        self.assertIn(reason["values"]["detail"], target["error"])
        self.assertEqual(backend.get("metrics")[1]["error_reason"], reason)
        self.assertEqual(backend.get("trace")[1]["cannot_start_reason"]["kind"], "trace_needs_zephyr")

    def test_f20_9_bad_data(self):
        backend, client = self.start(HELLO + BEAT)
        client.sendall(b"rubbish\n")
        target = backend.wait_for("target", lambda target: target["error"])
        self.assertEqual(target["error_reason"], {"kind": "bad_message", "values": {"detail": target["error"]}})

    def test_f20_9_elf_file_and_what_the_firmware_lacks(self):
        path = self.folder / "other.elf"
        path.write_bytes(elf(("f", 1, 2, 1), ("v", 2, 1, 1), build=OTHER_BUILD))
        backend, client = self.start(HELLO + BEAT, "--elf", path)
        target = backend.wait_for("target", lambda target: target["elf_error"])
        self.assertEqual(target["elf_error_reason"]["kind"], "elf_other_build")
        answer = backend.get("threads")[1]
        self.assertEqual(answer["error_reason"], {"kind": "lacks_option", "values": {"option": "CONFIG_ZRI_THREADS=y"}})

    def test_f20_9_comparison(self):
        backend = Backend(self, self.port, target=None)
        old, new = result(("a", 2)), result(("a", 7))
        status, answer = backend.post("compare", {"old": old, "new": {**new, "board": "other", "lost": 3}})
        self.assertEqual(status, 200)
        self.assertEqual(len(answer["warnings"]), len(answer["warning_reasons"]))
        self.assertEqual([reason["kind"] for reason in answer["warning_reasons"]], ["boards_differ", "steps_lost"])
        self.assertEqual(answer["warning_reasons"][1]["values"], {"title": "NEW", "count": 3})
        status, answer = backend.post("compare", {"old": {"format": 9}, "new": new})
        self.assertEqual((status, answer["error"][:5]), (400, "old: "))
        self.assertEqual(answer["error_reason"]["kind"], "result_format")
        self.assertEqual(answer["error_reason"]["values"]["side"], "old")


if __name__ == "__main__":
    unittest.main()
