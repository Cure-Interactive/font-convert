#!/usr/bin/env python3
# =============================================================================
# [🐍 Python Script] [📟 CLI] [🔤 Font Converter]
# =============================================================================
"""
font_convert_cli — CLI wrapper for font conversion.

Behavior matches the original script:
- Supported formats: ttf, otf, woff, woff2, svg
- Converts input into all other supported formats by default
- Outputs to same directory as the input by default
- EOT not supported (use online converter)

Usage:
  python font_convert_cli.py <font_file>
"""

from __future__ import annotations

import os
import sys
from typing import Optional

from font_convert_core import font_convert, load_font_settings, make_tee_log_fn


def _stdout_log(line: str) -> None:
  """
  Log helper for CLI.
  """
  print(line)


def main(argv: Optional[list[str]] = None) -> int:
  """
  CLI entrypoint.

  Args:
    argv:
      Optional argv override.

  Returns:
    Exit code.
  """
  args = argv if argv is not None else sys.argv[1:]
  if len(args) != 1:
    print("Usage: python font_convert_cli.py <font_file>")
    return 1

  input_font_file = args[0]

  try:
    settings = load_font_settings(input_font_file)

    output_dir = None
    formats = None
    overwrite = False

    if settings is not None:
      # If a per-font settings file exists (typically created by the GUI),
      # honor it so CLI + GUI stay in sync.
      overwrite = bool(settings.overwrite)

      if (not settings.use_default_output_dir) and settings.output_dir.strip():
        output_dir = settings.output_dir.strip()

      if (not settings.use_default_formats) and settings.selected_formats:
        formats = list(settings.selected_formats)

      _stdout_log("[💾 CFG] Using per-font settings file if present.")

    script_dir = os.path.abspath(os.path.dirname(__file__))
    tee_log, log_path = make_tee_log_fn(
      script_dir,               # => "<scriptdir>/__log"
      prefix="font_convert_cli",
      forward=_stdout_log,
    )
    tee_log(f"[🧾 FILE] {log_path}")

    font_convert(
      input_file=input_font_file,
      output_dir=output_dir,
      formats=formats,
      overwrite=overwrite,
      log=tee_log,
    )

  except Exception as e:
    print(f"[❌ ERROR] {e}")
    return 2

  return 0


if __name__ == "__main__":
  raise SystemExit(main())
