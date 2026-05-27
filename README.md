# Font Convert

GUI and CLI tool for converting a single font file between common font formats.

## Supported Formats

- TTF
- OTF
- WOFF
- WOFF2
- SVG

EOT output is not supported.

## Requirements

- Python 3.10+
- Dependencies from `requirements.txt`

## Install

```bash
python setup.py --venv
```

Or manually:

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

On Linux or macOS, activate the virtual environment with `source .venv/bin/activate`.

## Run The GUI

```bash
python font_convert_gui.py
```

## Run The CLI

```bash
python font_convert_cli.py path/to/font.ttf
```

Outputs are written beside the input file unless the GUI is given an output folder.

## Files

- `font_convert_gui.py`: desktop app
- `font_convert_cli.py`: command-line interface
- `font_convert_core.py`: conversion logic
- `requirements.txt`: runtime dependencies
- `wiki.md`: usage details
