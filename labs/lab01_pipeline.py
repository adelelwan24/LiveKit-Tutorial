"""Lab 1: the whole pipeline, one traced turn at a time. See docs/01-pipeline.md.

    uv run python labs/lab01_pipeline.py --stack local --lang en console
"""

import _path  # noqa: F401

from common.lab import Variant, make_server, run

VARIANTS = {"default": Variant("The stack's normal settings.")}

server = make_server("lab01", VARIANTS)

if __name__ == "__main__":
    run(server)
