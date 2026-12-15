"""Run unittest discovery and require a successful, non-skipped test."""
import sys
import unittest
from pathlib import Path


class CountPasses(unittest.TextTestResult):
    passes = 0

    def addSuccess(self, test):
        self.passes += 1
        super().addSuccess(test)


if __name__ == '__main__':
    sys.path.insert(0, str(Path.cwd()))
    suite = unittest.defaultTestLoader.discover('tests')
    result = unittest.TextTestRunner(resultclass=CountPasses, verbosity=2).run(suite)
    if not result.passes:
        sys.exit('No completed tests passed. Check discovery and skipped tests.')
    sys.exit(0 if result.wasSuccessful() else 1)
