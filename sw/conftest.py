import os
import sys

sys.path.insert(0, os.path.dirname(__file__))


def pytest_addoption(parser):
    parser.addoption("--update", action="store_true", default=False,
                     help="expect tests: rewrite the .expected files with the current output")
