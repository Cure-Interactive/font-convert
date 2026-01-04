#!/usr/bin/env python3
# =============================================================================
# [🐍 Python Script] [📟 CLI] [🔤 Font Converter]
# =============================================================================
"""
convert_font — CLI wrapper for font conversion.

Behavior matches the original script:
- Supported formats: ttf, otf, woff, woff2, svg :contentReference[oaicite:18]{index=18}
- Converts input into all other supported formats by default :contentReference[oaicite:19]{index=19}
- Outputs to same directory as the input by default :contentReference[oaicite:20]{index=20}
- EOT not supported (use online converter) :contentReference[oaicite:21]{index=21} :contentReference[oaicite:22]{index=22}

Usage:
  python convert_font.py <font_file>
"""

from __future__ import annotations

import sys
from typing import Optional

from convert_font_core import convert_font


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
    print("Usage: python convert_font.py <font_file>")
    return 1

  input_font_file = args[0]

  try:
    convert_font(
      input_file=input_font_file,
      output_dir=None,
      formats=None,
      overwrite=False,
      log=_stdout_log,
    )
  except Exception as e:
    print(f"[❌ ERROR] {e}")
    return 2

  return 0


if __name__ == "__main__":
  raise SystemExit(main())
