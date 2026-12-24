"""Build data/news/fomc.csv from the Federal Reserve's own public FOMC calendar pages (no key needed).
Decision = LAST day of each scheduled meeting, announced at 14:00 New York time.
Unscheduled / emergency meetings (e.g. March 2020) are NOT included - add them via the CSV import if you want them."""
import re, sys, urllib.request
import pandas as pd

UA = {"User-Agent": "Mozilla/5.0 (compatible; GoldSim-practice-tool/1.0)"}
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}
MON3 = {k[:3]: v for k, v in MONTHS.items()}

def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40).read().decode("utf8", "ignore")

def month_no(txt):
    """'Jul/Aug' or 'October/November' -> number of the LAST month named."""
    parts = [p.strip().lower() for p in re.split(r"[/]", txt) if p.strip()]
    return MON3[parts[-1][:3]]

def decision_date(year, month_txt, days_txt):
    nums = [int(x) for x in re.findall(r"\d+", days_txt)]
    first, last = nums[0], nums[-1]
    parts = [p for p in re.split(r"/", month_txt) if p.strip()]
    m_first = MON3[parts[0].strip().lower()[:3]]
    m_last = month_no(month_txt)
    if len(parts) == 1 and last < first:            # e.g. "31-1" written under a single month name
        m_last = m_first % 12 + 1
    y = year + (1 if (m_last < m_first) else 0)     # Dec -> Jan wrap (not expected)
    return pd.Timestamp(year=y, month=m_last, day=last)

rows = []
cal = get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm")
for m in re.finditer(r"(\d{4}) FOMC Meetings", cal):
    year = int(m.group(1)); nxt = re.search(r"\d{4} FOMC Meetings", cal[m.end():])
    sec = cal[m.end(): m.end() + (nxt.start() if nxt else len(cal))]
    for mm in re.finditer(r'fomc-meeting__month[^>]*><strong>([^<]+)</strong>.*?fomc-meeting__date[^>]*>([^<]+)<', sec, re.S):
        if "unscheduled" in sec[mm.start():mm.start() + 400].lower(): continue
        if not re.search(r"\d\s*-\s*\d", mm.group(2)): continue     # scheduled meetings are 2-day; single dates are other events
        rows.append(decision_date(year, mm.group(1), mm.group(2).replace("*", "")))
for y in (2017, 2018, 2019, 2020):
    h = get(f"https://www.federalreserve.gov/monetarypolicy/fomchistorical{y}.htm")
    for t in re.findall(r"<h5[^>]*>([^<]*Meeting - %d)</h5>" % y, h):
        if "unscheduled" in t or "cancelled" in t: continue      # emergency meetings: add via CSV import if wanted
        mt = re.match(r"(.+?)\s+([\d]+(?:-\d+)?)\s+Meeting", t)
        rows.append(decision_date(y, mt.group(1), mt.group(2)))
dates = sorted(set(d for d in rows if 2017 <= d.year <= 2027))
ev = pd.DataFrame({"date": dates})
ev["time_utc"] = (ev.date + pd.Timedelta(hours=14)).dt.tz_localize("America/New_York").dt.tz_convert("UTC").dt.tz_localize(None)
out = pd.DataFrame({"time_utc": ev.time_utc.dt.strftime("%Y-%m-%d %H:%M:%S"), "event": "FOMC Interest Rate Decision", "currency": "USD",
                    "impact": "high", "forecast": "", "previous": "", "actual": "", "source": "federalreserve.gov"})
out.to_csv("data/news/fomc.csv", index=False)
print(len(out), "FOMC decisions", out.time_utc.iloc[0], "->", out.time_utc.iloc[-1])
print(out.groupby(out.time_utc.str[:4]).size().to_dict())
