#test.py trivial template by D.S. Leonard, but make it your own.
import unittest
import subprocess

class TestProjectExecution(unittest.TestCase):
    """ A simple test to run the program and check exit status
        More detailed tests can be added as methods starting with test_
    """
    def test_runs_and_exits_cleanly(self):
        result = subprocess.run(
            ["uv", "run", "csp"],
            capture_output=True,
            text=True
        )
        self.assertEqual(
            result.returncode,
            0,
            f"Execution failed with code {result.returncode}.\nStderr: {result.stderr}"
        )

if __name__ == "__main__":
    unittest.main()