#!/usr/bin/env python3
# =============================================================================
# [🐍 Python Module] [🔤 Font Conversion Core] [🧩 Library]
# =============================================================================
"""
convert_font_core — reusable font conversion library for TTF/OTF/WOFF/WOFF2/SVG.

Purpose:
- Provide a GUI-safe, print-free core that converts a single font file into selected formats.
- Return structured results (success/failure per output) for UI/CLI display.
- Keep behavior aligned with the original CLI script:
  - Supported formats: ttf, otf, woff, woff2, svg
  - Output defaults to the input directory
  - EOT is not supported (use an online converter) :contentReference[oaicite:2]{index=2} :contentReference[oaicite:3]{index=3}

Design notes:
- The original script uses fontTools `TTFont` and sets `font.flavor` for woff/woff2. :contentReference[oaicite:4]{index=4}
- This core resets `font.flavor` appropriately so mixed saves are safer.
- WOFF2 requires `brotli` (fontTools will raise ImportError). We pre-check when possible.

Public API:
- get_supported_formats()
- detect_input_format(path)
- brotli_is_available()
- build_default_output_formats(input_ext, selected=None)
- convert_font(...)

Requirements:
- fonttools
- brotli (for woff2)

"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable, Iterable, List, Optional, Sequence, Set, Tuple

from fontTools.ttLib import TTFont


SUPPORTED_FORMATS: Tuple[str, ...] = ("ttf", "otf", "woff", "woff2", "svg")


@dataclass(frozen=True)
class ConversionResult:
  """
  Structured result for a single output file conversion.

  Attributes:
    input_path:
      Absolute or relative input font path provided to conversion.
    output_format:
      Output format extension (e.g., "woff2").
    output_path:
      Destination path produced (or attempted).
    ok:
      True if conversion succeeded, false otherwise.
    error:
      Error message if failed, else None.
  """
  input_path: str
  output_format: str
  output_path: str
  ok: bool
  error: Optional[str] = None


LogFn = Callable[[str], None]


def get_supported_formats() -> Tuple[str, ...]:
  """
  Get the supported output formats.

  Returns:
    A tuple of supported format extensions.
  """
  return SUPPORTED_FORMATS


def detect_input_format(input_path: str) -> str:
  """
  Detect and normalize the input font format from its filename extension.

  Args:
    input_path:
      Path to the input font file.

  Returns:
    Lowercased extension without dot, e.g. "ttf".

  Raises:
    ValueError:
      If the path has no extension.
  """
  _, ext = os.path.splitext(input_path)
  if not ext:
    raise ValueError("Input file has no extension; cannot detect format.")
  return ext.lower().lstrip(".")


def brotli_is_available() -> bool:
  """
  Check whether `brotli` is importable (required for WOFF2 saving in fontTools).

  Returns:
    True if brotli can be imported, else False.
  """
  try:
    import brotli  # noqa: F401
    return True
  except Exception:
    return False


def build_default_output_formats(
  input_ext: str,
  selected: Optional[Iterable[str]] = None,
) -> List[str]:
  """
  Build the output format list.

  Behavior:
  - If `selected` is None: returns all supported formats except the input_ext.
  - If `selected` is provided: returns only formats in `selected`, excluding input_ext,
    preserving SUPPORTED_FORMATS ordering.

  Args:
    input_ext:
      Input extension without dot, e.g. "ttf".
    selected:
      Optional iterable of formats requested.

  Returns:
    Ordered list of output formats.

  Raises:
    ValueError:
      If any selected format is unsupported.
  """
  input_ext = input_ext.lower()
  supported_set: Set[str] = set(SUPPORTED_FORMATS)

  if selected is None:
    return [f for f in SUPPORTED_FORMATS if f != input_ext]

  selected_set = {str(f).lower() for f in selected}
  unknown = sorted(selected_set - supported_set)
  if unknown:
    raise ValueError(f"Unsupported format(s): {unknown}. Supported: {list(SUPPORTED_FORMATS)}")

  return [f for f in SUPPORTED_FORMATS if (f in selected_set and f != input_ext)]


def convert_font(
  input_file: str,
  output_dir: Optional[str] = None,
  formats: Optional[Sequence[str]] = None,
  overwrite: bool = False,
  log: Optional[LogFn] = None,
) -> List[ConversionResult]:
  """
  Convert a single input font file into other formats.

  Args:
    input_file:
      Input font path (ttf/otf/woff/woff2/svg). :contentReference[oaicite:5]{index=5}
    output_dir:
      Directory to write outputs into. If None, uses input file directory. :contentReference[oaicite:6]{index=6}
    formats:
      Optional sequence of output formats to create. If None, creates all supported formats
      except the input format (original behavior). :contentReference[oaicite:7]{index=7}
    overwrite:
      If True, overwrite existing files. If False, skip existing outputs.
    log:
      Optional callback to receive log lines (GUI/CLI can display them).

  Returns:
    List of ConversionResult, one per requested output format (skips may be returned as ok=False with error).

  Raises:
    FileNotFoundError:
      If input_file does not exist.
    ValueError:
      If the input extension is unsupported or selected formats are unsupported.
  """
  if not os.path.isfile(input_file):
    raise FileNotFoundError(f"Input file not found: {input_file}")

  input_ext = detect_input_format(input_file)
  if input_ext not in SUPPORTED_FORMATS:
    raise ValueError(f"Unsupported input format: {input_ext}. Supported: {list(SUPPORTED_FORMATS)}")

  out_dir = output_dir if output_dir else os.path.dirname(os.path.abspath(input_file))
  os.makedirs(out_dir, exist_ok=True)

  requested_formats = build_default_output_formats(input_ext, formats)

  if "woff2" in requested_formats and not brotli_is_available():
    # Keep this as a result-level error for woff2, but still allow others.
    if log:
      log("[⚠️ WARN] brotli not installed; WOFF2 conversion will fail. Install: pip install brotli")

  base_name = os.path.splitext(os.path.basename(input_file))[0]
  results: List[ConversionResult] = []

  if log:
    log(f"[🔤 START] Input: {input_file}")
    log(f"[📁 OUT]   Output dir: {out_dir}")
    log(f"[🧾 PLAN] Formats: {requested_formats if requested_formats else '(none)'}")

  # Load once; reuse for all saves (same as your original pattern). :contentReference[oaicite:8]{index=8}
  font = TTFont(input_file)

  for output_format in requested_formats:
    out_path = os.path.join(out_dir, f"{base_name}.{output_format}")

    if (not overwrite) and os.path.exists(out_path):
      msg = "Output exists (skipped). Enable overwrite to replace."
      if log:
        log(f"[⏭️ SKIP] {out_path} — {msg}")
      results.append(ConversionResult(
        input_path=input_file,
        output_format=output_format,
        output_path=out_path,
        ok=False,
        error=msg,
      ))
      continue

    try:
      # Save in the appropriate format:
      # - For woff/woff2: set flavor then save
      # - For svg/ttf/otf: clear flavor and save
      if output_format in ("woff", "woff2"):
        font.flavor = output_format
      else:
        font.flavor = None

      font.save(out_path)

      if log:
        log(f"[✅ OK] {input_file} -> {out_path}")

      results.append(ConversionResult(
        input_path=input_file,
        output_format=output_format,
        output_path=out_path,
        ok=True,
        error=None,
      ))

    except ImportError as e:
      # Match original script intent re: brotli guidance. :contentReference[oaicite:9]{index=9}
      text = str(e)
      if "brotli" in text.lower():
        msg = "Brotli module is required for WOFF2 conversion. Install: pip install brotli"
      else:
        msg = f"ImportError while converting to {output_format}: {e}"

      if log:
        log(f"[❌ FAIL] {out_path} — {msg}")

      results.append(ConversionResult(
        input_path=input_file,
        output_format=output_format,
        output_path=out_path,
        ok=False,
        error=msg,
      ))

    except Exception as e:
      msg = f"Error while converting to {output_format}: {e}"
      if log:
        log(f"[❌ FAIL] {out_path} — {msg}")

      results.append(ConversionResult(
        input_path=input_file,
        output_format=output_format,
        output_path=out_path,
        ok=False,
        error=msg,
      ))

  # Best-effort reset.
  try:
    font.flavor = None
  except Exception:
    pass

  if log:
    ok_count = sum(1 for r in results if r.ok)
    fail_count = len(results) - ok_count
    log(f"[🏁 DONE] Success: {ok_count}  Fail: {fail_count}")
    log("For EOT support use an online converter as this is currently not supported.")  # :contentReference[oaicite:10]{index=10} :contentReference[oaicite:11]{index=11}

  return results
