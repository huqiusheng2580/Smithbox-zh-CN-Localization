# Smithbox Simplified Chinese Localization

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![Smithbox 3.0.0](https://img.shields.io/badge/Smithbox-3.0.0-green.svg)](https://github.com/ividyon/Smithbox)

An **unofficial** Simplified Chinese localization project for **Smithbox 3.0.0 / Elden Ring**, combining legacy translations, official game text, and local LLM translation with a fully auditable and resumable workflow.

> **This is not an official language pack.** The language pack is distributed via [Releases](../../releases), while this repository contains only reusable scripts, documentation, and terminology references.

---

## Features

- **Complete localization coverage**: UI strings, PARAM annotations, PARAM enums, PARAM row names, PARAM categories, plus GPARAM and TAE annotations/enums
- **pywebview desktop GUI**: seven-page interface (Overview, Version Check, Export, Translate, Package, QA & Index, Settings)
- **Local term index**: official glossary, translation memory, shipped translations and a hand-maintained term list merge into a local index; exact hits are reused without calling the model, and unknown multi-word proper nouns are skipped until someone adds a term
- **QA sampling**: round-based sampling without repeats plus a full audit, exported to an XLSX with verdict and suggestion columns that can be imported back
- **CLI equivalent**: every GUI operation has a matching command-line command
- **Version diff detection**: fingerprint-based English baseline tracks new/changed/removed entries after Smithbox updates
- **Translation memory**: translations are cached per target language and source text; restart and resume without mixing languages
- **Bilingual export**: per-category XLSX + JSON export, with optional "pending only" mode
- **Mod-entry filtering**: packaging automatically removes entries that exist in Chinese but not in English (mod additions)
- **Automatic backup**: every write creates a timestamped backup in `migration-backups/`
- **Multi-language UI**: the tool itself supports Chinese and English interfaces
- **Target-language selection**: 22 Smithbox PARAM languages with separate resource paths, prompts, and translation memories
- **Automatic language registration**: packaging and deployment generate UI, annotation, row-import, and language-display registrations

---

## Quick Start

### 1. Download the language pack

Download the latest `Smithbox-3.0.0-zh-CN-Assets.zip` from [Releases](../../releases).

### 2. Install

1. Close Smithbox
2. Back up the original `Assets/` folder in your Smithbox installation directory
3. Extract the zip's `Assets/` folder into your Smithbox 3.0.0 installation directory, overwriting existing files
4. Restart Smithbox and check UI, PARAM annotations, enums, and row names

The language pack includes only `Assets/Localization/Chinese`, `Assets/PARAM/ER`, and root `Assets/PARAM` config files. No other game data, models, textures, or regulation caches are included.

---

## Using the Localization Tool

### Desktop GUI (recommended)

```powershell
python tools/l10n_app.py
```

Six pages:
- **Overview**: coverage statistics for all resource types
- **Version Check**: record English baseline, detect changes after Smithbox updates
- **Export**: export bilingual XLSX/JSON by category; import edited workbooks back
- **Translate**: call local LM Studio, deduplicate by category, auto-apply translations
- **Package**: copy only official multi-language resources, clean mod-only entries, generate language registrations, validate zip contents with SHA256 checksum
- **Project-level aliases**: dedicated workflow for Characters, MapNames, EventFlags, and Parts; results stay local and are never shipped in the generic language pack
- **Settings**: install path, target language, model parameters, UI language (Chinese / English)

### Command Line

```powershell
python tools/l10n_cli.py status                    # coverage statistics
python tools/l10n_cli.py baseline                  # record English baseline
python tools/l10n_cli.py check                     # diff against baseline
python tools/l10n_cli.py export --category ui      # export bilingual table
python tools/l10n_cli.py translate --category ui   # translate with local model
python tools/l10n_cli.py package --version 3.0.0   # build both packs (Assets + Project)
python tools/l10n_cli.py deploy                    # copy to install directory
```

`package` writes two archives: `Smithbox-3.0.0-zh-CN-Assets.zip` (official multilanguage resources and language registrations, extract into the install folder) and `Smithbox-3.0.0-zh-CN-Project.zip` (project-level aliases at `.smithbox/Assets/Aliases`, extract into the Smithbox project folder). Both are listed in `dist/SHA256SUMS.txt`; install the Project pack only if you want Chinese aliases.

---

## For Developers: Custom Translation APIs

This project uses **LM Studio** by default, but the translation backend is intentionally simple to replace.

### Option A: Use any OpenAI-compatible API

The tool calls the standard OpenAI chat completions endpoint. To use a different provider (e.g., OpenAI, DeepSeek, Qwen, or a self-hosted model), edit `.env` or set environment variables:

```powershell
# .env file (gitignored)
LM_STUDIO_API_KEY=your-api-key-here
```

Then adjust the model and base URL in Settings, or via CLI config:

```powershell
python tools/l10n_cli.py --install "D:\path\to\Smithbox" translate --category ui
```

In `tools/smithbox_l10n/config.py`, the defaults are:
- `base_url`: `http://127.0.0.1:1234` (change to your provider's endpoint)
- `model`: your model name (change in Settings or config)

The request format in `tools/smithbox_l10n/llm.py` follows the OpenAI `/v1/chat/completions` schema. Any provider implementing this interface works out of the box.

### Option B: Implement a custom translator

To integrate a completely different translation service (e.g., Google Translate, DeepL, or a custom pipeline):

1. Open `tools/smithbox_l10n/llm.py`
2. Replace the `Client` class with your own implementation
3. Keep the `translate(source, category)` method signature: it receives an English source string and returns `(target, usage, review_flag)`
4. The validation logic (`validate_text`, `normalize_enum_prefix`) is preserved automatically

### Option C: Manual translation workflow

If you prefer human translation:

1. Export: `python tools/l10n_cli.py export --category ui --todo`
2. Edit the XLSX translation column in Excel or any spreadsheet tool
3. Import back: `python tools/l10n_cli.py apply --category ui --xlsx reports/exports/your-file.xlsx`

The import validates structure, preserves formatting, and creates backups automatically.

---

## Translation Memory & Resume

The tool is designed for long-running, interruptible translation sessions:

- Translations are cached in `work/state/tm.json` by `(category, source_text)`
- On restart, cached entries are reused without calling the model
- Official game text (`work/main/official_tm.json`) is used as a secondary fallback
- Only translations passing placeholder/printf/newline/enum-prefix validation are cached

This means you can close the tool, reboot, or switch sessions and continue exactly where you left off.

---

## Version Upgrade Workflow

When a new Smithbox version is released:

1. Install the new Smithbox version (keep a backup of the old one)
2. Open the tool → **Version Check** → **Record Current Version** (first time only)
3. On subsequent upgrades, click **Check Changes**
4. The tool rescans the install directory's English source and diffs against the baseline
5. Export pending entries → Translate → Package → Deploy

The baseline stores only English text fingerprints (MD5 hashes), so editing Chinese translations never triggers false positives.

---

## Packaging & Mod Filtering

The packaging step in `tools/smithbox_l10n/package.py` automatically cleans mod-only entries:

1. Entries present in Chinese but absent in English are **removed** (items, fields, options, row IDs)
2. Row name slots where English is empty but Chinese has text are **cleared** (mod additions)
3. Files that exist only in Chinese (e.g., `Developer-ImGui.json`) are **kept intact** — no entry-level cleaning is applied
4. Cleaning happens on a staging copy (`work/package/<timestamp>/Assets`), never on the working copy
5. Exclusion details are saved to `excluded.json` in the same directory

This rule is hardcoded in `model.filter_extra()` and can be reused for any version.

---

## Project Structure

```
localization-project/
├── docs/                   # Documentation (workflow, terminology, status)
├── tools/
│   ├── l10n_app.py         # pywebview GUI entry point
│   ├── l10n_cli.py         # CLI entry point
│   ├── web/                # Frontend (HTML / CSS / JS / i18n)
│   └── smithbox_l10n/      # Core modules
│       ├── config.py       # Paths, .env loading, settings
│       ├── model.py        # Resource models and alignment rules
│       ├── scan.py         # Coverage scanning
│       ├── baseline.py     # Version diff detection
│       ├── extract.py      # XLSX / JSON export
│       ├── translate.py    # Translation memory + LLM client
│       ├── apply.py        # Write-back with backup
│       ├── package.py      # Packaging with mod filtering
│       └── tasks.py        # Background task bus
├── work/
│   ├── state/              # baseline.json, tm.json (translation memory)
│   └── main/
│       └── official_tm.json  # Official game text reference
├── Assets/                 # Language pack (gitignored, distributed via Releases)
├── .env                    # API keys (gitignored)
├── .env.example            # API key template
└── README.md               # This file
```

---

## Documentation

- [Workflow & Tool Guide](docs/workflow.md)
- [Terminology & Localization Rules](docs/localization-guide.md)
- [Game Localization Style Guide](docs/localization-style.md)
- [Architecture & Flowcharts (drawio)](docs/architecture.drawio)
- [Translation Status & Quality Assessment](docs/translation-status.md)
- [Official Text Reference](work/main/official_tm.json)

---

## Contributing

Contributions are welcome! You can:

- Report translation errors or missing entries
- Submit improved translations via pull request
- Extend the tool with new features
- Adapt the tool for other languages (the architecture is language-agnostic)

Please read the [workflow guide](docs/workflow.md) before making changes.

---

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for details.

**Note on game content**: English and Chinese text extracted from Smithbox / Elden Ring remains the property of FromSoftware, Bandai Namco, and the Smithbox contributors. The MIT license applies only to the tooling, scripts, documentation, and translation workflow in this repository.

---

## Disclaimer

This is an unofficial fan-made localization project. It is not affiliated with, endorsed by, or connected to FromSoftware, Bandai Namco, or the Smithbox development team.
