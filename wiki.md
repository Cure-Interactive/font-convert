# Convert Font (GUI + CLI)

This tool converts a **single font file** into other common font formats.

✅ Supported: **TTF, OTF, WOFF, WOFF2, SVG**  
❌ Not supported: **EOT** (use an online converter if you need EOT)

You can use it as:

- **GUI app** (recommended)
- **Command line** (CLI)

---

## Quick Start (minimum steps)

### Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python font_convert_gui.py
````

### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python font_convert_gui.py
```

---

## Install / Setup (step-by-step)

### 1) Install Python

You need **Python 3.10+**.

To check:

```bash
python --version
```

On Windows, if `python` doesn’t work, try:

```powershell
py --version
```

### 2) Open a terminal in the tool folder

Open the folder where these files are located:

- `font_convert_gui.py`
- `requirements.txt`

Then open a terminal **in that folder**.

### 3) Create a virtual environment (recommended)

This keeps the install clean and avoids messing with your system Python.

#### Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If activation is blocked, run this once (current session only):

```powershell
Set-ExecutionPolicy -ExecutionPolicy Bypass -Scope Process
.\.venv\Scripts\Activate.ps1
```

#### Windows (CMD)

```bat
py -m venv .venv
.\.venv\Scripts\activate.bat
```

#### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 4) Install dependencies

```bash
pip install -r requirements.txt
```

**WOFF2 note:**
WOFF2 conversion requires `brotli`. It is included in `requirements.txt`, but if WOFF2 fails later, reinstall it:

```bash
pip install brotli
```

---

## Using the GUI (recommended)

### Start the app

```bash
python font_convert_gui.py
```

### Most common workflow (simple)

1. Click **Browse…** next to **Input Font File**
2. Select your font file (`.ttf`, `.otf`, `.woff`, `.woff2`, `.svg`)
3. (Optional) Choose an **Output Folder**

   - If you leave it blank, outputs will be placed **next to the input file**
4. Click **Convert**
5. Watch the **Log** and **Progress** bar
6. Click **Open Output Folder** to view results

### What gets created

The tool will create the same font name in other formats.

Example input:

- `MyFont.ttf`

Outputs (attempted):

- `MyFont.otf`
- `MyFont.woff`
- `MyFont.woff2`
- `MyFont.svg`

### Choosing formats (checkboxes)

- By default, it converts to **everything except the input’s format**
- You can uncheck formats you don’t want
- If you select **WOFF2** and `brotli` isn’t installed, the log will warn you

### Overwrite option

- **Overwrite OFF (default):** existing files are **skipped**
- **Overwrite ON:** existing output files are **replaced**

---

## Using the Command Line (CLI)

### Convert one file

```bash
python font_convert_cli.py path/to/font.ttf
```

Examples:

```bash
python font_convert_cli.py "C:\Fonts\MyFont.ttf"
python font_convert_cli.py ./fonts/MyFont.otf
```

What happens:

- Converts into **all other supported formats**
- Outputs go **beside the input file** (same folder)
- Prints success/failure lines in the terminal

---

## Troubleshooting (most common issues)

### WOFF2 fails / mentions brotli

Fix:

```bash
pip install brotli
```

### “No module named customtkinter” or “fontTools”

Your dependencies didn’t install (or you’re not in the venv).

Make sure your venv is activated, then run:

```bash
pip install -r requirements.txt
```

### Convert button does nothing / no outputs

Check:

- Did you select a supported file type?
- Look at the **Log** area for an error message.

### Permission error writing files

Choose an output folder you can write to (like your Desktop or Documents).

### EOT output?

Not supported by this tool. Use an online converter for EOT.

---

## Updating / Reinstalling (safe method)

If something gets weird, reinstall inside the venv:

```bash
pip install --upgrade --force-reinstall -r requirements.txt
```

---

## Closing / Cleaning up

To stop using the virtual environment:

```bash
deactivate
```

To remove everything this tool installed:

- delete the `.venv/` folder

---
