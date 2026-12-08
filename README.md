# AI Daily Report Agent

An automated **Telegram → Excel → Caption → Telegram** pipeline that fetches daily sales
files from a Telegram forum, updates an existing Excel report with the user's own
processing script, renders the result as native Excel table images, and posts an
AI–formatted daily summary back to a Telegram group — entirely on a schedule.

Built as the first portfolio project around a real, working production workflow.

---

## 🧩 Problem it solves

Every morning a sales analyst does the same manual routine:

1. Download daily + summary `.xlsx` files posted in a Telegram forum (from multiple topics).
2. Feed them into an Excel macro/script that updates a master report workbook
   (`Daily Report A1.xlsx`).
3. Manually read the key cells and type a formatted "sales performance H-1" caption.
4. Copy the relevant sheet ranges as images and post them, each with its caption,
   to a Telegram group.

This agent automates **all four steps** so the analyst just reviews the result.

---

## ⚙️ How it works (pipeline)

```
 Telegram forum                     Local machine (Windows + Office)
┌──────────────────────┐   ┌──────────────────────────────────────────────┐
│ Hesti Scheduler      │   │ daily-report-agent/                           │
│ Reporting            │   │                                                │
│  ├ Area 1 (regional) │──▶│ 1. ingest.py        download newest files     │
│  └ IH Daily (nat.)   │   │ 2. run_report.py    call daily.py (Excel)     │
└──────────────────────┘   │        └─► Daily Report A1.xlsx (updated)     │
                           │ 3. extract_summary.py  read numbers → json    │
                           │ 4. caption.py         build 4 caption blocks  │
                           │ 5. render_tables.py   export sheet ranges PNG │
                           │ 6. send_group.py      post to target group    │
                           │        └─► Daily Report Pagi (Telegram)       │
                           └──────────────────────────────────────────────┘
```

### The 6 components

| Step | Script | What it does |
|------|--------|--------------|
| 1. Ingest | `ingest.py` | Connects with **Telethon**, watches configured forum **topics**, classifies each file by name (`ih_dst_*` = daily, `ih_daily_summary_*` = summary; `sumbagut/teng/sel` → region), and downloads the newest ones to `incoming/`. Dedupes via `state.json`. |
| 2. Run report | `run_report.py` | Invokes the user's **existing** Excel processing script (`daily.py`) in a non-interactive `--auto` mode so no file-picker popups appear. The original processing logic is **never rewritten** — only wrapped. |
| 3. Extract | `extract_summary.py` | Reads `Daily Report A1.xlsx` and produces `summary.json`. This is the **single source of truth** the caption reads, so the AI never invents numbers. |
| 4. Caption | `caption.py` | Formats the JSON into the analyst's exact 4-block caption template (region summary + Top-level + 🔻 Bottom-3 MoM / WoW per sheet). |
| 5. Render | `render_tables.py` | Opens the workbook in **Excel via xlwings**, sets each sheet's exact table print-area, exports to PDF, and rasterises to PNG with **PyMuPDF + Pillow**. Because output comes from Excel itself, images match the workbook's real colors/borders/fonts — not a matplotlib re-draw. |
| 6. Publish | `send_group.py` | Posts the opening line, then **4 images each with its own caption** (1:1 with the 4 sheets) back to the configured Telegram group. |

An orchestrator, `publish.py`, chains these into one command, and a cron job
(`daily_run.py`) schedules the whole thing daily.

---

## 🗂 Project layout

```
daily-report-agent/
├── config.yaml            # paths, Telegram topics, send target, report script
├── .env                   # TELEGRAM_API_ID / TELEGRAM_API_HASH / session (git-ignored)
├── telegram_client.py     # shared Telethon helpers (credentials, session, chat resolve)
├── ingest.py              # download newest daily/summary files from forum topics
├── run_report.py          # orchestrate the user's daily.py in --auto mode
├── extract_summary.py     # workbook → summary.json (structured, no hallucination)
├── caption.py             # summary.json → 4 caption blocks
├── render_tables.py       # sheet ranges → Excel-native PNG images
├── send_group.py          # post opening + image/caption pairs to Telegram
├── publish.py             # run the full pipeline, in order
├── daily_run.py           # cron entrypoint (short status output)
├── incoming/              # downloaded source .xlsx
├── out/                   # rendered images + final outputs
├── state.json             # last processed message id (dedupe)
└── summary.json           # extracted numbers (caption input)
```

---

## 🧠 Why the numbers are trustworthy

The AI captioning model **never sees raw, free-form prompt text about the numbers**.
Instead:

1. `extract_summary.py` reads exact cell values from the workbook (columns B / Q / S / U / V
   = name, H-1, WoW, PS MtD, MoM).
2. Those exact values are stored in `summary.json`.
3. `caption.py` renders that JSON into the caption **deterministically** (formatting only).

The model is only responsible for the caption wording/format — the figures are hard-baked
from the file. This eliminates hallucinated numbers entirely.

---

## 🖼 Deliverable format (matches the analyst's manual template)

**Opening line**
```
Dear abang kakak berikut update sales Performance H-1
<DD-MM-YYYY>
```

**Then 4 images, each with its own caption**, one per workbook sheet:

| Sheet | Caption title | Content |
|-------|---------------|---------|
| A1 | **PS Performance Update** | Region rows (AREA 1 / SBU / SBT / SBS) + 🔻 Bottom-3 MoM & WoW (branch level) |
| SBU | **SUMBAGUT** | 🔻 Bottom-3 MoM & WoW (WOK level) |
| SBT | **SUMBAGTENG** | 🔻 Bottom-3 MoM & WoW (WOK level) |
| SBS | **SUMBAGSEL** | 🔻 Bottom-3 MoM & WoW (WOK level) |

Row format: `Name ➖ H-1 PS | WoW% | PS MtD Aug | MoM%`
(e.g. `AREA 1 ➖ 1,412 | +18.4% | 21,530 | -6.2%`)

---

## 📦 Tech stack

- **Python 3.11**
- **Telethon** — Telegram client (downloads + posts as the user account)
- **openpyxl** — workbook reading (extraction)
- **xlwings + Office Excel** — opens Excel to update the report and export native sheet images
- **PyMuPDF (fitz)** + **Pillow** — PDF → PNG rasterisation & whitespace cropping
- **PyYAML** — config
- **Hermes Agent cron** — scheduled daily execution (no-agent script job)

---

## 🚀 Quick start

**1. Provide Telegram credentials** in `.env`
```
TELEGRAM_API_ID=your_api_id
TELEGRAM_API_HASH=your_api_hash
TELEGRAM_SESSION=hesti_report
```

**2. Configure** `config.yaml` — topics, report script path, workbook path, send target.

**3. Log in once** (creates a reusable session)
```bash
python login.py
```

**4. Run the full pipeline**
```bash
python publish.py
```

**5. Schedule it** (Hermes cron) — every day at 08:30
```
30 8 * * *
```

---

## 🔒 Notes & trade-offs

- **Runs on the user's machine** because it drives local Excel — the PC must be on at
  schedule time.
- **daily.py logic is untouched** — it's invoked through a wrapper `--auto` mode; original
  processing stays 100% the user's.
- **Excel-native images** require MS Office installed (uses xlwings / Excel PDF-export).
- **Secrets** (`api_id`/`api_hash`, session file) are kept out of version control via `.gitignore`.

---

## 📌 Status

- ✅ Full pipeline working end-to-end, verified with real data
- ✅ Delivered to a test Telegram group ("Daily Report Pagi")
- ✅ Scheduled daily at 08:30 (Asia/Jakarta)
- 🔜 Extensible: add an AI analyst / insights layer, web dashboard, or multiple recipients
  on the stable base.