# Font Convert Wiki

Font Convert converts one font file into other common web and desktop font formats.

## Quick Start

```bash
python setup.py --venv
python font_convert_gui.py
```

Manual install:

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python font_convert_gui.py
```

On Linux or macOS, use `source .venv/bin/activate`.

## GUI Workflow

1. Start `font_convert_gui.py`.
2. Choose an input font file.
3. Choose the target formats.
4. Optionally choose an output folder.
5. Click Convert.

If no output folder is selected, converted files are written next to the source font.

## CLI Workflow

```bash
python font_convert_cli.py path/to/font.ttf
```

The CLI attempts all supported output formats except the input format.

## Supported Formats

- `.ttf`
- `.otf`
- `.woff`
- `.woff2`
- `.svg`

WOFF2 conversion depends on `brotli`, which is listed in `requirements.txt`.

## Runtime Files

The GUI may create local runtime files such as `config.json` or `__log/`. Those files are ignored by Git.
