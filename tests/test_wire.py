"""The vmm's own tests hold messages of later.proto as bytes. They are the ones
of wire.json, which Google's protobuf library made and which `later` is tested
by: what the two say to each other is one thing."""

import json
import pathlib
import re
import unittest

HERE = pathlib.Path(__file__).resolve().parent


class Wire(unittest.TestCase):
    def test_the_vmm_is_tested_by_the_same_bytes(self):
        patches = sorted((HERE.parent / "patches").rglob("0005-*.patch"))
        self.assertTrue(patches)
        for patch in patches:
            with self.subTest(patch=patch.parent.name):
                self.holds_known_bytes(patch)

    def holds_known_bytes(self, patch):
        tests = patch.read_text(encoding="utf-8").split("later/tests.rs", 1)[1]
        # A literal that goes on in the next line ends in a backslash.
        tests = re.sub(r"\\\n\+ *", "", tests)
        held = set(re.findall(r'"((?:[0-9a-f]{2}){4,})"', tests))
        known = json.loads((HERE / "wire.json").read_text(encoding="utf-8"))
        made = {case["hex"] for cases in known.values() for case in cases}
        self.assertGreaterEqual(len(held), 3)
        self.assertLessEqual(held, made)


if __name__ == "__main__":
    unittest.main()
