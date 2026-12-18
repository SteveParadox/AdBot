"""Export only the answer-free JSON array from a pinned panel."""
import runpy
import sys
from pathlib import Path

if __name__ == "__main__":
    grader = runpy.run_path(str(Path(__file__).resolve().with_name("grade.py")))
    grader["run"](["project", "development", *sys.argv[1:]])
