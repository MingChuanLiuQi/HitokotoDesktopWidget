# -*- coding: utf-8 -*-
"""Convenient source and PyInstaller entry point."""
from __future__ import annotations

import sys
from app.main import main

if __name__ == "__main__":
    sys.exit(main())
