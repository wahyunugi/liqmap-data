"""Event calendar: US Fed rate decisions (FOMC), US inflation reports (CPI) and crypto options expiries (1 Dec 2026).

Sources, read once by hand on 1 Dec 2026 and typed in below (update a few times a year):
  FOMC   https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm (2021 to 2027) and
         https://www.federalreserve.gov/monetarypolicy/fomchistorical2020.htm (2020). Decision at 14:00 New York time
         on the last meeting day. 2027 dates are tentative on the Fed page. Notation votes are not meetings, left out.
  CPI    https://www.bls.gov/bls/news-release/cpi.htm (past) and https://www.bls.gov/schedule/news_release/cpi.htm
         (coming). Release at 08:30 New York time. October 2025 was not published (US government shutdown).
  Options expiry: rule, not a list: Deribit monthly options expire on the last Friday of each month at 08:00 UTC;
         March, June, September and December are the big quarterly ones. Deribit is the largest crypto options venue.
Output data/calendar/events.csv: t (event time, UTC seconds), date_wib, time_wib, kind, note, source.
    python collector/calendar_events.py
"""
import csv, os
from datetime import datetime, date, time, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "calendar", "events.csv")
NY = ZoneInfo("America/New_York"); WIB = timezone(timedelta(hours=7))

FOMC = {  # decision day (last day of the meeting)
    2020: ["01-29", "03-03*", "03-15*", "04-29", "06-10", "07-29", "09-16", "11-05", "12-16"],
    2021: ["01-27", "03-17", "04-28", "06-16", "07-28", "09-22", "11-03", "12-15"],
    2022: ["01-26", "03-16", "05-04", "06-15", "07-27", "09-21", "11-02", "12-14"],
    2023: ["02-01", "03-22", "05-03", "06-14", "07-26", "09-20", "11-01", "12-13"],
    2024: ["01-31", "03-20", "05-01", "06-12", "07-31", "09-18", "11-07", "12-18"],
    2025: ["01-29", "03-19", "05-07", "06-18", "07-30", "09-17", "10-29", "12-10"],
    2026: ["01-28", "03-18", "04-29", "06-17", "07-29", "09-16", "10-28", "12-09"],
    2027: ["01-27t", "03-17t", "04-28t", "06-09t", "07-28t", "09-15t", "10-27t", "11-17t"],
}
# 2020-03-03: the Fed page lists the unscheduled meeting as 2 March; the cut was announced 3 March 10:00 New York time.
CPI = ["2020-02-13", "2020-03-11", "2020-04-10", "2020-05-12", "2020-06-10", "2020-07-14", "2020-08-12", "2020-09-11",
       "2020-10-13", "2020-11-12", "2020-12-10", "2021-01-13", "2021-02-10", "2021-03-10", "2021-04-13", "2021-05-12",
       "2021-06-10", "2021-07-13", "2021-08-11", "2021-09-14", "2021-10-13", "2021-11-10", "2021-12-10", "2022-01-12",
       "2022-02-10", "2022-03-10", "2022-04-12", "2022-05-11", "2022-06-10", "2022-07-13", "2022-08-10", "2022-09-13",
       "2022-10-13", "2022-11-10", "2022-12-13", "2023-01-12", "2023-02-14", "2023-03-14", "2023-04-12", "2023-05-10",
       "2023-06-13", "2023-07-12", "2023-08-10", "2023-09-13", "2023-10-12", "2023-11-14", "2023-12-12", "2024-01-11",
       "2024-02-13", "2024-03-12", "2024-04-10", "2024-05-15", "2024-06-12", "2024-07-11", "2024-08-14", "2024-09-11",
       "2024-10-10", "2024-11-13", "2024-12-11", "2025-01-15", "2025-02-12", "2025-03-12", "2025-04-10", "2025-05-13",
       "2025-06-11", "2025-07-15", "2025-08-12", "2025-09-11", "2025-10-24", "2025-12-18", "2026-01-13", "2026-02-13",
       "2026-03-11", "2026-04-10", "2026-05-12", "2026-06-10", "2026-07-14", "2026-08-12", "2026-09-11", "2026-10-14",
       "2026-11-10", "2026-12-10", "2027-01-13", "2027-02-11", "2027-03-10", "2027-04-13", "2027-05-12", "2027-06-10",
       "2027-07-14", "2027-08-11", "2027-09-14", "2027-10-14", "2027-11-10", "2027-12-10"]
SRC_FOMC = "federalreserve.gov FOMC calendars (read 1 Dec 2026)"
SRC_CPI = "bls.gov CPI release archive and schedule (read 1 Dec 2026)"


def ny(d, hh, mm):
    return datetime.combine(d, time(hh, mm), tzinfo=NY).astimezone(timezone.utc)


def last_friday(y, m):
    d = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
    return d - timedelta(days=(d.weekday() - 4) % 7)


def build():
    ev = []
    for y, days in FOMC.items():
        for s in days:
            d = date(y, int(s[:2]), int(s[3:5]))
            if s.endswith("*"):
                when = ny(d, 10, 0) if s.startswith("03-03") else ny(d, 17, 0)
                ev.append((when, "fomc", "unscheduled Fed decision", SRC_FOMC))
            else:
                ev.append((ny(d, 14, 0), "fomc", "Fed rate decision" + (" (tentative date)" if s.endswith("t") else ""), SRC_FOMC))
    for s in CPI:
        d = date.fromisoformat(s); ev.append((ny(d, 8, 30), "cpi", "US inflation report (CPI)", SRC_CPI))
    for y in range(2020, 2028):
        for m in range(1, 13):
            d = last_friday(y, m); q = m in (3, 6, 9, 12)
            ev.append((datetime.combine(d, time(8, 0), tzinfo=timezone.utc), "expiry_quarterly" if q else "expiry_monthly",
                       "Deribit options expiry, " + ("quarterly (big)" if q else "monthly"), "rule: last Friday 08:00 UTC"))
    ev.sort()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["t", "date_wib", "time_wib", "kind", "note", "source"])
        for when, kind, note, src in ev:
            lw = when.astimezone(WIB)
            w.writerow([int(when.timestamp()), lw.strftime("%Y-%m-%d"), lw.strftime("%H:%M"), kind, note, src])
    return ev


if __name__ == "__main__":
    ev = build(); print(f"{len(ev)} events written to {OUT}")
