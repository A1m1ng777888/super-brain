"""Produce a portable report without network requests or a web server.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
import argparse
import json
from pathlib import Path


def render(data):
    template = Path(__file__).with_name("report.html").read_text(encoding="utf8")
    payload = json.dumps(data, ensure_ascii=False, separators=(",",":")).replace("<", r"\u003c")
    return template.replace("__DECADE_JSON__",payload)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("results",type=Path)
    p.add_argument("out",type=Path)
    args = p.parse_args()
    if args.out.suffix != ".html":
        p.error("expected .html output")
    data = json.loads(args.results.read_text(encoding="utf8"))
    with args.out.open("x",encoding="utf8") as handle:
        handle.write(render(data))
