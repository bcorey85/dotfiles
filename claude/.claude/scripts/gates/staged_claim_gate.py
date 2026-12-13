#!/usr/bin/env python3
"""Old name of turn_end_gate.py, kept until settings.json names the new file; fail-open as that gate is."""

import os
import runpy

runpy.run_path(os.path.join(os.path.dirname(os.path.realpath(__file__)), "turn_end_gate.py"), run_name="__main__")
