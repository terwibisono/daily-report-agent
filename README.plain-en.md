# Daily Report Agent

This agent moves daily sales files from Telegram into an Excel report. It updates the workbook, exports the table images, and posts a caption to a Telegram group. It runs on a schedule and needs no help from the analyst.

The project was the first portfolio build around a live production workflow.

## The problem

Every morning, a sales analyst repeats the same routine by hand:

1. Download the daily and summary `.xlsx` files from the topics of a Telegram forum.
2. Load the files into an Excel script. The script updates the master workbook, `Daily Report A1.xlsx`.
3. Read the key cells. Type the caption for the sales result of H-1.
4. Copy the sheet ranges as images. Post each image with its caption to a Telegram group.

The agent does all four steps. The analyst only checks the result.

## How the pipeline works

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

### The six steps

| Step | Script | Action |
|------|--------|--------|
| 1. Ingest | `ingest.py` | Connects with Telethon. Watches the configured forum topics. Classifies each file by name: `ih_dst_*` is a daily file and `ih_daily_summary_*` is a summary file. Reads `sumbagut`, `teng`, or `sel` as the region. Downloads the newest files to `incoming/` and records each file in `state.json` so that it does not download the same file twice. |
| 2. Run report | `run_report.py` | Runs the Excel script that the analyst already has (`daily.py`) in `--auto` mode, so no file picker opens. The agent wraps the original logic and does not rewrite it. |
| 3. Extract | `extract_summary.py` | Reads `Daily Report A1.xlsx` and writes `summary.json`. The caption reads this file only, so the AI cannot invent a number. |
| 4. Caption | `caption.py` | Fills the 4-block caption template of the analyst: region summary, Top level, and Bottom 3 MoM and WoW for each sheet. |
| 5. Render | `render_tables.py` | Opens the workbook in Excel through xlwings. Sets the print area of each sheet and exports a PDF. Converts the PDF to PNG with PyMuPDF and Pillow. The images come from Excel, so the colors, borders, and fonts match the workbook. |
| 6. Publish | `send_group.py` | Posts the opening line, then the 4 images with one caption each. Each image matches one sheet. |

The orchestrator `publish.py` runs the six steps with one command. The cron job `daily_run.py` starts it every day.
