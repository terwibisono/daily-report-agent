"""Watch incoming/ for the missing Sumbagsel summary file for date 2026-08-20."""
import time, os, sys

TARGET = os.path.join("C:/Users/Admin/daily-report-agent/incoming",
                      "ih_daily_summary_sumbagsel_2026-08-20.xlsx")

seen = set(os.listdir(os.path.dirname(TARGET)))
print(f"[{time.strftime('%H:%M:%S')}] Watching for: {os.path.basename(TARGET)}")
print(f"[{time.strftime('%H:%M:%S')}] Incoming currently has: {len([f for f in seen if f.endswith('.xlsx')])} xlsx")
sys.stdout.flush()

while True:
    if os.path.exists(TARGET):
        sz = os.path.getsize(TARGET)
        print(f"READY|{time.strftime('%H:%M:%S')}|{os.path.basename(TARGET)}|size={sz}")
        sys.stdout.flush()
        break
    now = os.listdir(os.path.dirname(TARGET))
    if set(now) != seen:
        new = set(now) - seen
        seen = set(now)
        for f in sorted(new):
            print(f"NEW|{time.strftime('%H:%M:%S')}|{f}")
        sys.stdout.flush()
    time.sleep(30)