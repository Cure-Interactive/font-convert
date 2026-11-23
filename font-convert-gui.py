#!/usr/bin/env python3
# =============================================================================
# [🐍 Python Script] [🪟 CustomTkinter GUI] [🔤 Font Converter]
# =============================================================================
"""
font_convert_gui — CustomTkinter GUI wrapper for font conversion.

Adds persistence:
- Recent input files (up to 10 by default) stored in local `config.json` beside this script.
- Per-font settings stored beside the input font file as:
    font_convert_<SANITIZED_FONT_BASENAME>.json

Per-font settings saved/loaded:
- Output folder (optional)
- Selected output formats (or "default" behavior)
- Overwrite toggle

Run:
  python font_convert_gui.py
"""

from __future__ import annotations

import os
import queue
import threading
import time
from dataclasses import dataclass
from typing import Dict, Optional

import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

from font_convert_core import (
  SUPPORTED_FORMATS,
  AppConfig,
  FontSettings,
  PERSIST_APP_CONFIG_FILENAME,
  PERSIST_DEFAULT_MAX_RECENT,
  brotli_is_available,
  font_convert,
  detect_input_format,
  load_app_config,
  load_font_settings,
  make_tee_log_fn,
  norm_path,
  now_iso_local,
  push_recent_file,
  save_app_config,
  save_font_settings,
)

# =============================================================================
# Persistence (shared helpers live in font_convert_core)
# =============================================================================

# =============================================================================
# Windows Taskbar Identity (AppUserModelID)
# =============================================================================

def set_windows_app_user_model_id(app_id: str) -> None:
  """
  Set an explicit Windows AppUserModelID for this process (best-effort).

  Why this matters:
  - Windows uses AppUserModelID for taskbar grouping and often which icon is shown.
  - Without it, you may see the python.exe icon or inconsistent taskbar behavior.

  Notes:
  - No-op on non-Windows.
  - Call this BEFORE creating the Tk/CTk window (i.e., early in main()).
  """
  try:
    if os.name != "nt":
      return

    import ctypes  # stdlib, Windows-only usage

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(str(app_id))
  except Exception:
    # Best-effort; do not break app startup.
    return

APP_USER_MODEL_ID = "CureInteractive.FontConvert"

# =============================================================================
# Window Icon (title bar / taskbar best-effort)
# =============================================================================

def set_window_icon(root, ico_path: str, png_path: str) -> None:
  """
  Best-effort window icon:
  - Windows: root.iconbitmap(.ico)
  - Linux/macOS: root.iconphoto(.png)
  Keeps a reference to PhotoImage to avoid GC.
  """
  ico_abs = os.path.abspath(ico_path) if ico_path else ""
  png_abs = os.path.abspath(png_path) if png_path else ""

  # Windows: .ico
  try:
    if ico_abs and os.path.isfile(ico_abs):
      root.iconbitmap(ico_abs)
  except Exception:
    pass

  # Cross-platform: .png
  try:
    if png_abs and os.path.isfile(png_abs):
      img = tk.PhotoImage(file=png_abs)
      root.iconphoto(True, img)
      root._iconphoto_ref = img  # prevent garbage collection
  except Exception:
    pass


@dataclass
class UiEvent:
  """
  Event sent from worker thread to UI thread.

  type:
    "log" | "progress" | "done" | "error"
  """
  type: str
  message: str = ""
  progress: float = 0.0


def _open_folder(path: str) -> bool:
  """
  Try to open a folder in the OS file explorer.

  Args:
    path:
      Folder path.

  Returns:
    True if an open command was issued, False otherwise.
  """
  import sys

  path = os.path.abspath(path)
  if not os.path.isdir(path):
    return False

  try:
    if os.name == "nt":
      os.startfile(path)  # type: ignore[attr-defined]
      return True

    # POSIX: linux / mac
    import subprocess
    if sys.platform == "darwin":
      subprocess.Popen(["open", path])
    else:
      subprocess.Popen(["xdg-open", path])
    return True
  except Exception:
    return False

APP_TITLE = "Font Convert - Cure Interactive"

class ConvertFontApp(ctk.CTk):
  """
  Main GUI application.
  """

  def __init__(self) -> None:
    super().__init__()

    self._SCRIPT_DIR = os.path.abspath(os.path.dirname(__file__))

    set_window_icon(
      self,
      os.path.join(self._SCRIPT_DIR, "icon.ico"),
      os.path.join(self._SCRIPT_DIR, "icon.png"),
    )

    # --- Window ---
    self.title(APP_TITLE)
    self.geometry("920x620")
    self.minsize(860, 560)

    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")

    # --- Persistence (app-wide) ---
    self._APP_CONFIG_PATH = os.path.join(self._SCRIPT_DIR, PERSIST_APP_CONFIG_FILENAME)
    self._app_cfg: AppConfig = load_app_config(
      self._APP_CONFIG_PATH,
      default_max_recent=PERSIST_DEFAULT_MAX_RECENT,
    )

    # Mirrors used by UI logic.
    self._max_recent: int = int(self._app_cfg.max_recent)
    self._recent_files: list[str] = list(self._app_cfg.recent_files)

    # Keep tidy on startup (best-effort).
    save_app_config(self._APP_CONFIG_PATH, self._app_cfg)

    # --- State ---
    self._worker_thread: Optional[threading.Thread] = None
    self._events: "queue.Queue[UiEvent]" = queue.Queue()

    self._input_path_var = tk.StringVar(value="")
    self._output_dir_var = tk.StringVar(value="")

    self._overwrite_var = tk.BooleanVar(value=False)

    self._format_vars: Dict[str, tk.BooleanVar] = {
      fmt: tk.BooleanVar(value=True) for fmt in SUPPORTED_FORMATS
    }

    self._progress_var = tk.DoubleVar(value=0.0)

    # Input dropdown uses _input_path_var (typeable CTkComboBox); no separate recent var.

    # --- Layout ---
    self._build_ui()

    # Populate input dropdown from recent history
    self._refresh_input_menu()

    # Poll events queue.
    self.after(50, self._poll_events)

  # =============================================================================
  # PERSISTENCE (APP CONFIG)
  # =============================================================================

  def _dedupe_keep_order(self, items: list[str]) -> list[str]:
    """
    Dedupe list while preserving order.

    Note:
      This is kept for backwards compatibility, but delegates to core helper.
    """
    from font_convert_core import dedupe_keep_order as _dedupe
    return _dedupe(items)

  def _filter_existing_recent(self, items: list[str]) -> list[str]:
    """
    Remove non-existent files from the recent list.

    Note:
      This is kept for backwards compatibility, but delegates to core helper.
    """
    from font_convert_core import filter_existing_files as _filter
    return _filter(items)

  def _save_app_config(self) -> None:
    """
    Write app config to local config.json (beside this script).
    """
    self._app_cfg = AppConfig(
      max_recent=int(self._max_recent),
      recent_files=list(self._recent_files[: self._max_recent]),
    )
    save_app_config(self._APP_CONFIG_PATH, self._app_cfg)

  def _push_recent(self, input_path: str) -> None:
    """
    Add an input font file to the recent list (front), dedupe, trim, persist.
    """
    self._app_cfg = push_recent_file(self._app_cfg, input_path)
    self._max_recent = int(self._app_cfg.max_recent)
    self._recent_files = list(self._app_cfg.recent_files)
    save_app_config(self._APP_CONFIG_PATH, self._app_cfg)
    self._refresh_input_menu()

  def _refresh_input_menu(self) -> None:
    """
    Update the Input Font File dropdown values from recent history.
    Uses CTkComboBox (typeable).
    """
    values = list(self._recent_files)
    if not values:
      values = ["(none)"]

    # Update dropdown list
    self._input_entry.configure(values=values, state="normal")

    # If current input is empty, prefer the most recent real path
    cur = (self._input_path_var.get() or "").strip()
    if (not cur) and values and values[0] != "(none)":
      self._input_path_var.set(values[0])

  # =============================================================================
  # PERSISTENCE (PER-FONT SETTINGS)
  # =============================================================================

  def _load_font_settings(self, input_path: str) -> Optional[FontSettings]:
    """
    Load per-font settings JSON stored beside the font file.

    Returns:
      FontSettings if present and valid, else None.
    """
    try:
      return load_font_settings(input_path)
    except Exception:
      return None

  def _save_font_settings(self, input_path: str) -> None:
    """
    Save current UI settings for a given font into the font's directory.
    Best-effort only.
    """
    try:
      if not input_path or (not os.path.isfile(input_path)):
        return

      # Formats: if none checked => "default behavior" (all except input ext).
      selected = [fmt for fmt in SUPPORTED_FORMATS if self._format_vars[fmt].get()]
      use_default_formats = (len(selected) == 0)

      out_dir = self._output_dir_var.get().strip()
      use_default_output_dir = (out_dir == "")

      settings = FontSettings(
        use_default_output_dir=bool(use_default_output_dir),
        output_dir=str(out_dir),
        use_default_formats=bool(use_default_formats),
        selected_formats=tuple(selected),
        overwrite=bool(self._overwrite_var.get()),
      )

      save_font_settings(input_path, settings)
    except Exception:
      # Silent by design (don’t spam UI).
      pass

  def _apply_font_settings_or_defaults(self, input_path: str) -> None:
    """
    Apply per-font settings if present; otherwise apply defaults:
    - Default formats: all except input ext
    - Output dir: blank (means "use input folder" at convert time)
    - Overwrite: False
    """
    settings = self._load_font_settings(input_path)

    # Defaults first
    self._overwrite_var.set(False)
    self._output_dir_var.set("")  # keep optional; core will default to input folder
    self._apply_default_format_selection_for_input(input_path)

    if settings is None:
      return

    # Overwrite
    self._overwrite_var.set(bool(settings.overwrite))

    # Output dir
    if (not settings.use_default_output_dir) and settings.output_dir.strip():
      self._output_dir_var.set(settings.output_dir.strip())
    else:
      self._output_dir_var.set("")

    # Formats
    if (not settings.use_default_formats) and settings.selected_formats:
      sel_set = {str(x).lower() for x in settings.selected_formats}
      for fmt in SUPPORTED_FORMATS:
        self._format_vars[fmt].set(fmt in sel_set)
    else:
      self._apply_default_format_selection_for_input(input_path)

  # =============================================================================
  # UI BUILD
  # =============================================================================

  def _build_ui(self) -> None:
    """
    Build UI controls.
    """
    outer = ctk.CTkFrame(self, corner_radius=12)
    outer.pack(fill="both", expand=True, padx=14, pady=14)

    # Top: inputs
    top = ctk.CTkFrame(outer, corner_radius=12)
    top.pack(fill="x", padx=12, pady=(12, 8))

    # Input row
    row1 = ctk.CTkFrame(top, fg_color="transparent")
    row1.pack(fill="x", padx=10, pady=(10, 6))

    ctk.CTkLabel(row1, text="Input Font File:", width=140, anchor="w").pack(side="left")

    self._input_entry = ctk.CTkComboBox(
      row1,
      variable=self._input_path_var,
      values=list(self._recent_files) if self._recent_files else ["(none)"],
      command=self._on_input_combo_selected,
      state="normal",
    )
    self._input_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

    ctk.CTkButton(row1, text="Browse…", width=110, command=self._pick_input).pack(side="left")

    # Output row
    row2 = ctk.CTkFrame(top, fg_color="transparent")
    row2.pack(fill="x", padx=10, pady=(0, 10))

    ctk.CTkLabel(row2, text="Output Folder (optional):", width=140, anchor="w").pack(side="left")

    self._output_entry = ctk.CTkEntry(
      row2,
      textvariable=self._output_dir_var,
      placeholder_text="Defaults to input folder",
    )
    self._output_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

    ctk.CTkButton(row2, text="Browse…", width=110, command=self._pick_output_dir).pack(side="left")

    # Middle: options
    mid = ctk.CTkFrame(outer, corner_radius=12)
    mid.pack(fill="x", padx=12, pady=(0, 8))

    mid_inner = ctk.CTkFrame(mid, fg_color="transparent")
    mid_inner.pack(fill="x", padx=10, pady=10)

    # Formats
    fmt_box = ctk.CTkFrame(mid_inner, corner_radius=10)
    fmt_box.pack(side="left", fill="x", expand=True, padx=(0, 10))

    ctk.CTkLabel(fmt_box, text="Output Formats:", anchor="w").pack(fill="x", padx=10, pady=(10, 6))

    fmt_row = ctk.CTkFrame(fmt_box, fg_color="transparent")
    fmt_row.pack(fill="x", padx=10, pady=(0, 10))

    for fmt in SUPPORTED_FORMATS:
      ctk.CTkCheckBox(
        fmt_row,
        text=fmt.upper(),
        variable=self._format_vars[fmt],
        onvalue=True,
        offvalue=False,
        command=self._on_format_toggle,
      ).pack(side="left", padx=(0, 10))

    # Right-side toggles
    toggle_box = ctk.CTkFrame(mid_inner, corner_radius=10)
    toggle_box.pack(side="left", fill="y")

    ctk.CTkLabel(toggle_box, text="Options:", anchor="w").pack(fill="x", padx=10, pady=(10, 6))

    ctk.CTkCheckBox(
      toggle_box,
      text="Overwrite existing outputs",
      variable=self._overwrite_var,
      onvalue=True,
      offvalue=False,
      command=self._on_overwrite_toggle,
    ).pack(anchor="w", padx=10, pady=(0, 10))

    # Action row
    actions = ctk.CTkFrame(outer, corner_radius=12)
    actions.pack(fill="x", padx=12, pady=(0, 8))

    actions_inner = ctk.CTkFrame(actions, fg_color="transparent")
    actions_inner.pack(fill="x", padx=10, pady=10)

    self._btn_convert = ctk.CTkButton(actions_inner, text="Convert", command=self._start_convert, width=140)
    self._btn_convert.pack(side="left")

    self._btn_open_out = ctk.CTkButton(actions_inner, text="Open Output Folder", command=self._open_output_folder, width=160)
    self._btn_open_out.pack(side="left", padx=(10, 0))

    self._btn_clear = ctk.CTkButton(actions_inner, text="Clear Log", command=self._clear_log, width=120)
    self._btn_clear.pack(side="right")

    # Progress
    prog = ctk.CTkFrame(outer, corner_radius=12)
    prog.pack(fill="x", padx=12, pady=(0, 8))

    prog_inner = ctk.CTkFrame(prog, fg_color="transparent")
    prog_inner.pack(fill="x", padx=10, pady=10)

    self._progress = ctk.CTkProgressBar(prog_inner)
    self._progress.pack(side="left", fill="x", expand=True, padx=(0, 10))
    self._progress.set(0.0)

    self._lbl_progress = ctk.CTkLabel(prog_inner, text="0%")
    self._lbl_progress.pack(side="left")

    # Log
    log_box = ctk.CTkFrame(outer, corner_radius=12)
    log_box.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    ctk.CTkLabel(log_box, text="Log:", anchor="w").pack(fill="x", padx=10, pady=(10, 6))

    self._log = ctk.CTkTextbox(log_box, wrap="word")
    self._log.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    self._append_log("[🧩 READY] Select an input font to begin.")

  # =============================================================================
  # UI HELPERS
  # =============================================================================

  def _append_log(self, line: str) -> None:
    """
    Append a line to the log textbox.
    """
    ts = time.strftime("%H:%M:%S")
    self._log.insert("end", f"{ts} {line}\n")
    self._log.see("end")

  def _set_progress(self, value: float) -> None:
    """
    Set progress bar and label (0..1).
    """
    value = max(0.0, min(1.0, value))
    self._progress.set(value)
    pct = int(round(value * 100.0))
    self._lbl_progress.configure(text=f"{pct}%")

  def _clear_log(self) -> None:
    """
    Clear log output.
    """
    self._log.delete("1.0", "end")
    self._append_log("[🧹 CLEARED]")

  def _on_input_combo_selected(self, value: str) -> None:
    """
    Called when the user picks an item from the Input Font File dropdown.
    """
    v = (value or "").strip()
    if not v or v == "(none)":
      return

    self._select_input_font(v, source="recent")

  def _select_input_font(self, path: str, source: str = "browse") -> None:
    """
    Centralized “select input font” behavior:
    - set input path
    - push recent
    - apply per-font settings (or defaults)
    - log
    """
    if not path:
      return

    path = norm_path(path)
    if not os.path.isfile(path):
      messagebox.showerror("Input Font File", f"Input file not found:\n{path}")
      return

    self._input_path_var.set(path)
    self._push_recent(path)

    # Apply saved settings (or defaults)
    self._apply_font_settings_or_defaults(path)

    self._append_log(f"[📄 INPUT:{source.upper()}] {path}")

  def _pick_input(self) -> None:
    """
    Pick an input font file.
    """
    path = filedialog.askopenfilename(
      title="Select Font File",
      filetypes=[
        ("Font files", "*.ttf *.otf *.woff *.woff2 *.svg"),
        ("All files", "*.*"),
      ],
    )
    if not path:
      return

    self._select_input_font(path, source="browse")

  def _pick_output_dir(self) -> None:
    """
    Pick an output directory.
    """
    path = filedialog.askdirectory(title="Select Output Folder")
    if not path:
      return
    self._output_dir_var.set(path)
    self._append_log(f"[📁 OUT] {path}")

    # Persist per-font settings immediately (best-effort).
    in_path = self._input_path_var.get().strip()
    if in_path:
      self._save_font_settings(in_path)

  def _open_output_folder(self) -> None:
    """
    Open the output folder (or input folder if output not set).
    """
    out_dir = self._output_dir_var.get().strip()
    if not out_dir:
      in_path = self._input_path_var.get().strip()
      out_dir = os.path.dirname(os.path.abspath(in_path)) if in_path else ""

    if not out_dir:
      messagebox.showinfo("Open Output Folder", "No output folder is set yet.")
      return

    if _open_folder(out_dir):
      self._append_log(f"[📂 OPEN] {out_dir}")
    else:
      messagebox.showerror("Open Output Folder", f"Could not open:\n{out_dir}")

  def _on_overwrite_toggle(self) -> None:
    """
    Called when overwrite checkbox toggles; persist for current font.
    """
    in_path = self._input_path_var.get().strip()
    if in_path:
      self._save_font_settings(in_path)

  def _on_format_toggle(self) -> None:
    """
    Called when any format checkbox toggles.
    """
    # Soft warning for woff2 if brotli is missing.
    if self._format_vars["woff2"].get() and (not brotli_is_available()):
      self._append_log("[⚠️ WARN] WOFF2 selected but brotli is not installed. Install: pip install brotli")

    # Persist per-font settings immediately (best-effort).
    in_path = self._input_path_var.get().strip()
    if in_path:
      self._save_font_settings(in_path)

  def _apply_default_format_selection_for_input(self, input_path: str) -> None:
    """
    Set checkbox defaults:
    - all formats checked except the input format (mirrors original behavior).
    """
    try:
      ext = detect_input_format(input_path)
    except Exception:
      return

    for fmt in SUPPORTED_FORMATS:
      self._format_vars[fmt].set(True)

    if ext in self._format_vars:
      self._format_vars[ext].set(False)

  # =============================================================================
  # CONVERSION
  # =============================================================================

  def _start_convert(self) -> None:
    """
    Start background conversion.
    """
    if self._worker_thread and self._worker_thread.is_alive():
      messagebox.showinfo("Convert", "Conversion is already running.")
      return

    input_path = self._input_path_var.get().strip()
    if not input_path:
      messagebox.showerror("Convert", "Please select an input font file.")
      return

    if not os.path.isfile(input_path):
      messagebox.showerror("Convert", f"Input file not found:\n{input_path}")
      return

    # Persist immediately before running
    self._push_recent(input_path)
    self._save_font_settings(input_path)

    out_dir = self._output_dir_var.get().strip() or None

    selected_formats = [fmt for fmt in SUPPORTED_FORMATS if self._format_vars[fmt].get()]
    overwrite = bool(self._overwrite_var.get())

    # If user unchecked everything, treat as "default behavior" (all except input).
    formats_for_core = selected_formats if selected_formats else None

    self._set_progress(0.0)
    self._append_log("[🚀 RUN] Starting conversion…")

    self._btn_convert.configure(state="disabled")

    self._worker_thread = threading.Thread(
      target=self._worker_convert,
      args=(input_path, out_dir, formats_for_core, overwrite),
      daemon=True,
    )
    self._worker_thread.start()

  def _worker_convert(
    self,
    input_path: str,
    out_dir: Optional[str],
    formats_for_core: Optional[list[str]],
    overwrite: bool,
  ) -> None:
    """
    Worker thread for conversion.
    """
    def _ui_log(line: str) -> None:
      self._events.put(UiEvent(type="log", message=line))

    tee_log, log_path = make_tee_log_fn(
      self._SCRIPT_DIR,          # => "<scriptdir>/__log"
      prefix="font_convert_gui",
      forward=_ui_log,
    )

    try:
      # Progress: estimate by number of requested outputs.
      if formats_for_core is None:
        # Default is all except input.
        input_ext = detect_input_format(input_path)
        planned = [f for f in SUPPORTED_FORMATS if f != input_ext]
      else:
        input_ext = detect_input_format(input_path)
        planned = [f for f in formats_for_core if f != input_ext]

      total = max(1, len(planned))
      done = 0

      tee_log(f"[🧾 FILE] {log_path}")
      tee_log("[🧾 PLAN] " + (", ".join(planned) if planned else "(none)"))

      results = font_convert(
        input_file=input_path,
        output_dir=out_dir,
        formats=formats_for_core,
        overwrite=overwrite,
        log=tee_log,
      )

      # Update progress using results count.
      for _ in results:
        done += 1
        self._events.put(UiEvent(type="progress", progress=float(done) / float(total)))

      ok = sum(1 for r in results if r.ok)
      fail = len(results) - ok

      self._events.put(UiEvent(type="done", message=f"Done. Success: {ok}  Fail: {fail}"))

    except Exception as e:
      self._events.put(UiEvent(type="error", message=str(e)))

  def _poll_events(self) -> None:
    """
    Poll worker->UI events.
    """
    try:
      while True:
        ev = self._events.get_nowait()
        if ev.type == "log":
          self._append_log(ev.message)
        elif ev.type == "progress":
          self._set_progress(ev.progress)
        elif ev.type == "done":
          self._append_log(f"[🏁 DONE] {ev.message}")
          self._btn_convert.configure(state="normal")
        elif ev.type == "error":
          self._append_log(f"[❌ ERROR] {ev.message}")
          self._btn_convert.configure(state="normal")
          messagebox.showerror("Conversion Error", ev.message)
    except queue.Empty:
      pass

    self.after(50, self._poll_events)


def main() -> None:
  """
  App entrypoint.
  """
  # Must happen early for best taskbar behavior on Windows.
  set_windows_app_user_model_id(APP_USER_MODEL_ID)

  app = ConvertFontApp()
  app.mainloop()


if __name__ == "__main__":
  main()
