#!/usr/bin/env python3
# =============================================================================
# [🐍 Python Module] [🔤 Font Conversion Core] [🧩 Library]
# =============================================================================
"""
font_convert_core — reusable font conversion library for TTF/OTF/WOFF/WOFF2/SVG.

Purpose:
- Provide a GUI-safe, print-free core that converts a single font file into selected formats.
- Return structured results (success/failure per output) for UI/CLI display.
- Keep behavior aligned with the original CLI script:
  - Supported formats: ttf, otf, woff, woff2, svg
  - Output defaults to the input directory
  - EOT is not supported (use an online converter)

Design notes:
- The original script uses fontTools `TTFont` and sets `font.flavor` for woff/woff2.
- This core resets `font.flavor` appropriately so mixed saves are safer.
- WOFF2 requires `brotli` (fontTools will raise ImportError). We pre-check when possible.

Public API (conversion):
- get_supported_formats()
- detect_input_format(path)
- brotli_is_available()
- build_default_output_formats(input_ext, selected=None)
- font_convert(...)

Public API (persistence helpers):
- now_iso_local()
- safe_read_json(path)
- safe_write_json(path, data)
- norm_path(p)
- dedupe_keep_order(items)
- filter_existing_files(items)
- sanitize_basename_for_settings(basename)
- per_font_settings_path(input_font_path)
- load_font_settings(input_font_path)
- save_font_settings(input_font_path, settings)
- load_app_config(path, default_max_recent=...)
- save_app_config(path, cfg)
- push_recent_file(cfg, input_font_path)

Requirements:
- fonttools
- brotli (for woff2)

"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from fontTools.ttLib import TTFont


SUPPORTED_FORMATS: Tuple[str, ...] = ("ttf", "otf", "woff", "woff2", "svg")

# =============================================================================
# Logging (file sink) — always write to "__log"
# =============================================================================

def ensure_log_dir(base_dir: str) -> str:
  """
  Ensure a "__log" folder exists under base_dir.

  Args:
    base_dir:
      The folder that should contain "__log".

  Returns:
    Absolute path to the "__log" folder.
  """
  d = os.path.join(os.path.abspath(base_dir), "__log")
  os.makedirs(d, exist_ok=True)
  return d


def build_run_log_path(log_dir: str, prefix: str = "run") -> str:
  """
  Create a timestamped log file path inside log_dir.

  Example:
    __log/run_2026-01-18T21-03-44.log
  """
  ts = now_iso_local().replace(":", "-").replace("T", "-")
  return os.path.join(log_dir, f"{prefix}_{ts}.log")


def make_tee_log_fn(
  base_dir_for_log: str,
  *,
  prefix: str = "run",
  forward: Optional[LogFn] = None,
) -> tuple[LogFn, str]:
  """
  Create a log function that ALWAYS appends to a file in base_dir_for__log/__log,
  and optionally forwards to another log callback (GUI textbox, stdout, etc).

  Returns:
    (tee_log_fn, log_file_path)
  """
  log_dir = ensure_log_dir(base_dir_for_log)
  path = build_run_log_path(log_dir, prefix=prefix)

  # Open once; keep it simple. Line-buffered.
  f = open(path, "a", encoding="utf-8", buffering=1)

  def _tee(line: str) -> None:
    try:
      f.write(line.rstrip("\n") + "\n")
    except Exception:
      pass
    if forward:
      try:
        forward(line)
      except Exception:
        pass

  return _tee, path

# =============================================================================
# Persistence helpers (shared by CLI + GUI)
# =============================================================================

PERSIST_DEFAULT_MAX_RECENT: int = 10
PERSIST_APP_CONFIG_FILENAME: str = "config.json"
PERSIST_PER_FONT_SETTINGS_PREFIX: str = "font_convert_"


def now_iso_local() -> str:
  """
  Get an ISO-like local timestamp string (no timezone suffix).

  Returns:
    Timestamp string in the form "YYYY-MM-DDTHH:MM:SS".
  """
  return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


def safe_read_json(path: str) -> Dict[str, Any]:
  """
  Best-effort JSON read. Returns {} on any failure.

  Args:
    path:
      JSON file path.

  Returns:
    Dict-like JSON object, or {} if missing/invalid.
  """
  try:
    if not os.path.isfile(path):
      return {}
    with open(path, "r", encoding="utf-8") as f:
      data = json.load(f)
    return data if isinstance(data, dict) else {}
  except Exception:
    return {}


def safe_write_json(path: str, data: Dict[str, Any]) -> bool:
  """
  Best-effort JSON write (atomic replace). Returns True if written.

  Args:
    path:
      Destination JSON file path.
    data:
      Dict-like JSON object to write.

  Returns:
    True if write succeeded, else False.
  """
  try:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
      json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)
    return True
  except Exception:
    return False


def norm_path(p: str) -> str:
  """
  Normalize a filesystem path for storage (abs + normpath).

  Args:
    p:
      Any filesystem path.

  Returns:
    Normalized absolute path.
  """
  return os.path.normpath(os.path.abspath(p))


def dedupe_keep_order(items: Iterable[str]) -> List[str]:
  """
  Dedupe a sequence while preserving order.

  Args:
    items:
      Sequence of strings.

  Returns:
    New list with duplicates removed (first occurrence kept).
  """
  seen: Set[str] = set()
  out: List[str] = []
  for x in items:
    if x in seen:
      continue
    seen.add(x)
    out.append(x)
  return out


def filter_existing_files(items: Iterable[str]) -> List[str]:
  """
  Filter an iterable of paths to only those that exist as files.

  Args:
    items:
      Iterable of filesystem paths.

  Returns:
    List of paths that exist and are files.
  """
  out: List[str] = []
  for p in items:
    try:
      if os.path.isfile(p):
        out.append(p)
    except Exception:
      pass
  return out


def sanitize_basename_for_settings(basename: str) -> str:
  """
  Sanitize a font basename for settings filenames.

  Behavior:
  - Keeps letters/numbers/._-
  - Collapses whitespace to underscores
  - Converts all other characters to underscores
  - Never returns an empty string

  Args:
    basename:
      File basename without extension (e.g., "My Font").

  Returns:
    Safe filename fragment.
  """
  s = re.sub(r"\s+", "_", (basename or "").strip())
  s = re.sub(r"[^A-Za-z0-9._-]+", "_", s)
  return s or "font"


def per_font_settings_path(input_font_path: str) -> str:
  """
  Get the per-font settings file path stored beside the font file:
    font_convert_<SANITIZED_FONT_BASENAME>.json

  Args:
    input_font_path:
      Path to the input font file.

  Returns:
    Absolute path to the per-font settings JSON.
  """
  in_abs = norm_path(input_font_path)
  d = os.path.dirname(in_abs)
  base = os.path.splitext(os.path.basename(in_abs))[0]
  safe = sanitize_basename_for_settings(base)
  return os.path.join(d, f"{PERSIST_PER_FONT_SETTINGS_PREFIX}{safe}.json")


@dataclass(frozen=True)
class FontSettings:
  """
  Settings persisted per input font file.

  Notes:
  - These settings are stored *beside the input font file* so both GUI and CLI
    can share them without needing global state.

  Attributes:
    use_default_output_dir:
      If True, output_dir is ignored and the input file directory is used.
    output_dir:
      Output directory when use_default_output_dir is False.
    use_default_formats:
      If True, selected_formats is ignored and core uses default format behavior:
      "all supported formats except the input format".
    selected_formats:
      Explicit list of formats to output (ttf/otf/woff/woff2/svg).
    overwrite:
      Whether to overwrite existing outputs.
  """
  use_default_output_dir: bool = True
  output_dir: str = ""
  use_default_formats: bool = True
  selected_formats: Tuple[str, ...] = ()
  overwrite: bool = False

  def to_json_dict(self, input_path: str) -> Dict[str, Any]:
    """
    Convert to a JSON-serializable dict (includes normalized input_path + updated_at).

    Args:
      input_path:
        Input font file path (used for storage record only).

    Returns:
      Dict for JSON persistence.
    """
    return {
      "input_path": norm_path(input_path),
      "use_default_output_dir": bool(self.use_default_output_dir),
      "output_dir": str(self.output_dir or ""),
      "use_default_formats": bool(self.use_default_formats),
      "selected_formats": list(self.selected_formats),
      "overwrite": bool(self.overwrite),
      "updated_at": now_iso_local(),
    }


def _font_settings_from_json(data: Dict[str, Any]) -> Optional[FontSettings]:
  """
  Internal: validate/normalize a JSON dict into FontSettings.

  Args:
    data:
      Raw dict read from JSON.

  Returns:
    FontSettings if valid enough, else None.
  """
  try:
    if not isinstance(data, dict):
      return None

    use_default_output_dir = bool(data.get("use_default_output_dir", True))
    output_dir = data.get("output_dir", "")
    if not isinstance(output_dir, str):
      output_dir = ""

    use_default_formats = bool(data.get("use_default_formats", True))
    sel = data.get("selected_formats", [])
    if not isinstance(sel, list):
      sel = []

    sel_norm: List[str] = []
    for x in sel:
      if isinstance(x, str) and x.strip():
        sel_norm.append(x.strip().lower())

    # Keep only supported formats, preserve SUPPORTED_FORMATS ordering.
    sel_set = set(sel_norm)
    sel_ordered = tuple([f for f in SUPPORTED_FORMATS if f in sel_set])

    overwrite = bool(data.get("overwrite", False))

    return FontSettings(
      use_default_output_dir=use_default_output_dir,
      output_dir=output_dir.strip(),
      use_default_formats=use_default_formats,
      selected_formats=sel_ordered,
      overwrite=overwrite,
    )
  except Exception:
    return None


def load_font_settings(input_font_path: str) -> Optional[FontSettings]:
  """
  Load per-font settings stored beside the input font file.

  Args:
    input_font_path:
      Path to the input font file.

  Returns:
    FontSettings if present and valid, else None.
  """
  try:
    path = per_font_settings_path(input_font_path)
    data = safe_read_json(path)
    return _font_settings_from_json(data)
  except Exception:
    return None


def save_font_settings(input_font_path: str, settings: FontSettings) -> bool:
  """
  Save per-font settings stored beside the input font file.

  Args:
    input_font_path:
      Path to the input font file.
    settings:
      Settings to persist.

  Returns:
    True if written successfully, else False.
  """
  try:
    if not input_font_path or (not os.path.isfile(input_font_path)):
      return False
    path = per_font_settings_path(input_font_path)
    return safe_write_json(path, settings.to_json_dict(input_font_path))
  except Exception:
    return False


@dataclass
class AppConfig:
  """
  App-wide config persisted beside the GUI script.

  Attributes:
    max_recent:
      Max number of recent files to keep.
    recent_files:
      List of normalized file paths (most recent first).
  """
  max_recent: int = PERSIST_DEFAULT_MAX_RECENT
  recent_files: List[str] = field(default_factory=list)

  def to_json_dict(self) -> Dict[str, Any]:
    """
    Convert to JSON dict (includes updated_at).

    Returns:
      Dict suitable for JSON persistence.
    """
    return {
      "max_recent": int(self.max_recent),
      "recent_files": list(self.recent_files),
      "updated_at": now_iso_local(),
    }


def load_app_config(path: str, default_max_recent: int = PERSIST_DEFAULT_MAX_RECENT) -> AppConfig:
  """
  Load the GUI app config from a JSON file.

  Behavior:
  - Best-effort read; falls back to defaults on any failure.
  - Normalizes + dedupes recent file paths.
  - Filters missing files.
  - Trims to max_recent.

  Args:
    path:
      Path to config.json (usually beside the GUI script).
    default_max_recent:
      Default max_recent if missing/invalid.

  Returns:
    AppConfig instance.
  """
  data = safe_read_json(path)

  max_recent = default_max_recent
  try:
    mr = data.get("max_recent", default_max_recent)
    max_recent = int(mr)
  except Exception:
    max_recent = default_max_recent

  if max_recent <= 0:
    max_recent = default_max_recent

  recent_raw = data.get("recent_files", [])
  if not isinstance(recent_raw, list):
    recent_raw = []

  recent: List[str] = []
  for p in recent_raw:
    if isinstance(p, str) and p.strip():
      recent.append(norm_path(p))

  recent = dedupe_keep_order(recent)
  recent = filter_existing_files(recent)
  recent = recent[:max_recent]

  return AppConfig(max_recent=max_recent, recent_files=recent)


def save_app_config(path: str, cfg: AppConfig) -> bool:
  """
  Save the GUI app config to disk.

  Args:
    path:
      Destination JSON path.
    cfg:
      AppConfig instance.

  Returns:
    True if written, else False.
  """
  return safe_write_json(path, cfg.to_json_dict())


def push_recent_file(cfg: AppConfig, input_font_path: str) -> AppConfig:
  """
  Add an input font file to the recent list (front), dedupe, trim.

  Args:
    cfg:
      Existing app config.
    input_font_path:
      Input font path to add.

  Returns:
    New AppConfig with updated recent_files.
  """
  p = norm_path(input_font_path)
  if not os.path.isfile(p):
    return cfg

  items = [p] + [x for x in cfg.recent_files if x != p]
  items = items[: max(1, int(cfg.max_recent))]
  return AppConfig(max_recent=int(cfg.max_recent), recent_files=items)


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


def font_convert(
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
      Input font path (ttf/otf/woff/woff2/svg).
    output_dir:
      Directory to write outputs into. If None, uses input file directory.
    formats:
      Optional sequence of output formats to create. If None, creates all supported formats
      except the input format (original behavior).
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

  # Load once; reuse for all saves.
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
    log("For EOT support use an online converter as this is currently not supported.")

  return results
