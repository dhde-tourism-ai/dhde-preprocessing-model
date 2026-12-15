#!/usr/bin/env python3
"""
Download JMA weather for the given nodes into the workspace's jma_cache/ and
nothing else, so later `build_node.py` runs read the cache and need no network.

Why: on an empty workspace, building a node scrapes JMA one day at a time
(1 s apart, from the node's start_date), which dominates build time.

Usage:
    python scripts/prefetch_weather.py tojinbo fukui_station ...
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from dhde_preprocessing.config import load_node_config
from dhde_preprocessing.sources.weather import load_weather


def main(nodes: list[str]) -> None:
    for node_key in nodes:
        t0 = time.time()
        _, report = load_weather(load_node_config(node_key))
        print(f"{node_key}: {report.status if hasattr(report, 'status') else report} "
              f"({time.time() - t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
