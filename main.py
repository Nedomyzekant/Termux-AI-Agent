#!/usr/bin/env python3
"""Main entrypoint for Termux AI Agent."""

import sys

from termux_agent.cli.app import main

if __name__ == "__main__":
    sys.exit(main())
