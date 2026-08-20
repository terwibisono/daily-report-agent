# 🤖 AI Daily Report Agent

Automates the monotonous daily reporting loop: **watch a Telegram forum → download new
data files → update an Excel report with your own script → post a formatted summary back
to Telegram** — every day, on a schedule.

> This repository is a **template / reference implementation**. All company-specific
> values (group names, topic IDs, file names, region keys, paths, sample outputs) are
> placeholders. Copy `config.example.yaml` → `config.yaml` and fill in your own.

---

## ✨ What it does

Given a **Telegram forum** where data files are posted daily, the agent:

1. 📥 **Downloads** the newest files from configured forum **topics** (using your own
   Telethon session — no API server needed).
2. 📊 **Runs your existing Excel-processing script** in a non-interactive `--auto` mode
   (wraps it; never rewrites your logic) to update a master workbook.
3. 🔢 **Extracts** the exact numbers you want to show into a structured `summary.json` so
   the AI caption can never invent figures.
4. 🖼 **Renders** each sheet's table as an image **using Excel itself** (via xlwings →
   PDF → PNG), preserving the real colors/borders/fonts.
5. 💬 **Posts** the formatted caption + the table images back to any Telegram group,
   on a schedule.

---

## 🧱 Architecture

```
 ┌───────────────────────┐        ┌──────────────────────────────────────────────┐
 │   Telegram (your acct)│        │  This project (runs on your PC / CI)          │
 │  ┌─────────────────┐  │        │                                                │
 │  │  Forum topics   │  │        │  ┌────────────┐   ┌────────────────────────┐  │
 │  │  - Regional     │──┼────────┼─▶│ ingest.py  │   │  your_script.py       │  │
 │  │  - National     │  │        │  └─────┬──────┘   │  (YOUR code, untouched)│  │
 │  └─────────────────┘  │        │        │          └────────────┬───────────┘  │
 │                        │        │        ▼                       │              │
 │  ┌─────────────────┐  │        │  ┌─────────────┐               ▼              │
 │  │  Report group   │◀─┼────────┼──│ send_group  │      ┌────────────────┐       │
 │  │  (output)       │  │        │  └──────▲──────┘      │  report.xlsx   │       │
 │  └─────────────────┘  │        │         │             └───────┬────────┘       │
 └───────────────────────┘        │  ┌──────┴───────┐             │                 │
                                   │  │  caption.py  │◀────────────┘                 │
                                   │  └──────┬───────┘                               │
                                   │          ▼                                      │
                                   │  ┌───────────────┐   ┌──────────────────────┐   │
                                   │  │  extract_sum- │   │  render_tables.py    │   │
                                   │  │  mary.py      │   │  (Excel -> PDF->PNG)  │   │
                                   │  └───────────────┘   └──────────────────────┘   │
                                   └──────────────────────────────────────────────────┘
```

### Pipeline steps

| Step | Script | Purpose |
|------|--------|---------|
| 1. Ingest | `ingest.py` | Log into Telegram (Telethon session), iterate configured forum topics, download newest daily + summary files by **filename pattern**, dedupe with `state.json` |
| 2. Run report | `run_report.py` | Invoke **your existing script** with the downloaded files; no file-dialog popups |
| 3. Extract | `extract_summary.py` | Read targeted cells (column mapping) from the updated workbook → `summary.json` |
| 4. Caption | `caption.py` | Deterministically format the JSON into caption blocks. AI may rephrase, but **numbers come from the file only** |
| 5. Render | `render_tables.py` | Open workbook in Excel (xlwings), set each sheet's print area, export to PDF, rasterize to PNG (PyMuPDF + Pillow) |
| 6. Publish | `send_group.py` | Post opening line + 4× (table image + caption) to the target group |
| — | `publish.py` | Orchestrate the whole pipeline (step ordering, temp dirs, exit codes) |
| — | `daily_run.py` | Cron entry point (prints short status; exit code for alerting) |

---

## 📁 Project layout

```
daily-report-agent/
├── README.md
├── LICENSE
├── requirements.txt
├── .env.example            # copy to .env, fill API keys
├── config.example.yaml     # copy to config.yaml, fill values
├── telegram_client.py      # shared Telethon helpers
├── ingest.py               # download files from forum topics
├── run_report.py           # call user's processing script in auto mode
├── extract_summary.py      # workbook → summary.json
├── caption.py              # summary.json → caption blocks
├── render_tables.py        # sheets → Excel-native PNG images
├── send_group.py           # post to Telegram group
├── publish.py              # full-pipeline orchestrator
├── daily_run.py            # cron entry point
├── demos/                  # add your OWN sample outputs here (see below)
├── incoming/               # downloaded .xlsx (gitignored)
├── out/                    # generated images (gitignored)
└── state.json              # dedupe state (gitignored)
```

> **Demos:** put your own example output (sample `summary.json`, a rendered table PNG, a
> caption text) in `demos/`. This keeps the repo useful as a template without including
> any private data.

---

## 🚀 Getting started

### Prerequisites
- **Python 3.10+** (tested on 3.11)
- **Windows** (for Excel automation). Non-Windows works for Telegram-only parts.
- **MS Excel** (any recent version) if you use the Excel-native renderer.
- A **Telegram account** (the bot-less approach uses your own account via
  [Telethon](https://docs.telethon.dev/)). Get API credentials from
  [my.telegram.org → API development tools](https://my.telegram.org/).

### Install

```bash
git clone <your-repo-url>
cd daily-report-agent
python -m venv .venv
source .venv/bin/activate        # or .venv\Scripts\activate on Windows
pip install -r requirements.txt

# On Windows (Excel automation)
pip install xlwings pywin32
```

### Configure

```bash
cp .env.example .env             # fill in TELEGRAM_API_ID / TELEGRAM_API_HASH
cp config.example.yaml config.yaml
# edit config.yaml — set your channel, topic IDs, filenames config, paths, send target
```

### Login (one time)

```bash
python login.py
# Follow the prompts (phone + code). This creates a reusable session file.
```

### Run

```bash
python publish.py                 # full pipeline
python publish.py --skip ingest   # reuse already-downloaded files
python publish.py --dry           # build everything except send
```

### Schedule

Example daily at 08:30 (cron):
```cron
30 8 * * * cd /path/to/daily-report-agent && .venv/bin/python daily_run.py
```
On Windows you'd use Task Scheduler (or any scheduler you prefer).

---

## 🧠 How it avoids hallucinated numbers

1. The caption **never** takes free-form data. It reads **exact cell coordinates**
   (configurable via column mapping) into a nested `summary.json`.
2. `caption.py` formats that JSON deterministically into the template (region totals,
   worst-3 MoM / WoW, etc.). The AI is only free to reword/title the blocks — the
   numbers are hard-coded into the message.

---

## 📄 License

MIT License — see [LICENSE](LICENSE).

## 🙏 Acknowledgements

- [Telethon](https://github.com/LonamiWebs/telethon) — Telegram client
- [openpyxl](https://openpyxl.readthedocs.io/) — Excel reading
- [xlwings](https://github.com/xlwings/xlwings) — Excel automation
- [PyMuPDF](https://github.com/pymupdf/PyMuPDF) — PDF rasterization
- [Pillow](https://python-pillow.org/) — image processing
