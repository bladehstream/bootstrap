"""Discover unittest tests. Optional controller-supplied IDs must actually pass."""
import argparse
import json
import sys
import unittest
from pathlib import Path


class Passes(unittest.TextTestResult):
    def startTestRun(self):
        self.passed = []

    def addSuccess(self, test):
        self.passed.append(test.id())
        super().addSuccess(test)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--require', action='append', default=[])
    parser.add_argument('--zero-skips', action='store_true')
    args = parser.parse_args()
    sys.path.insert(0, str(Path.cwd()))
    suite = unittest.defaultTestLoader.discover('tests')
    result = unittest.TextTestRunner(resultclass=Passes, verbosity=2).run(suite)
    missing = sorted(set(args.require) - set(result.passed))
    ok = bool(result.passed and result.wasSuccessful() and not missing
              and not (args.zero_skips and result.skipped))
    print(json.dumps(dict(ok=ok, executed=result.testsRun, passed=result.passed,
                          skipped=[t.id() for t,_ in result.skipped], missing=missing)))
    if not result.passed:
        sys.exit('No completed tests passed. Check discovery and skipped tests.')
    sys.exit(0 if ok else 1)
