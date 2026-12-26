"""The check that the finished program runs on itself, run on the source too."""
import unittest

from core.selftest import check


class SelfCheckTest(unittest.TestCase):
    def test_everything_the_program_needs_works_including_heic(self):
        check()


if __name__ == "__main__":
    unittest.main()
