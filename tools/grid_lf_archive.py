"""Archive ERCOT's Seven-Day Load Forecast by Model and Weather Zone (NP3-565-CD), every hourly vintage.

Why: ERCOT's MIS keeps this report for only 7 days, and the grid desk has history of just one vintage
(09:30 the day before). Keeping every vintage and every model lets us test a by-model blend and a
midnight run once enough days pile up. Public report, no certificate. Research only.

Keeps, for each posted file, the system total for the next three operating days, per model:
  data/grid/lf_archive/np3565_YYYY-MM.csv.gz   (gzip members appended; posting month)
    posted, delivery_date, he, dst, model, in_use, system_total
  data/grid/lf_archive/seen.txt                 doclookupIds already archived
Run once or more a day (the daily workflow does); each run picks up whatever is new.
"""
import csv
import datetime as dt
import gzip
import io
import os
import re
import sys
import zipfile

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "grid", "lf_archive")
MIS_LIST = "https://www.ercot.com/misapp/GetReports.do"
MIS_DOC = "https://www.ercot.com/misdownload/servlets/mirDownload"
REPORT = 14837  # NP3-565-CD
ZONES = ["coast", "east", "farwest", "north", "northcentral", "southcentral", "southern", "west"]
KEEP_DAYS = 3

S = requests.Session()
S.headers["User-Agent"] = "dewpoint-research/1.0"


def listing():
    html = S.get(MIS_LIST, params={"reportTypeId": REPORT}, timeout=60).text
    # Each row: file name, then its download link.
    pairs = re.findall(r"([\w.]+?\.zip)</td>.*?doclookupId=(\d+)", html, flags=re.S)
    return [(name, doc) for name, doc in pairs if name.lower().endswith("_csv.zip")]


def posted_from_name(name):
    m = re.search(r"\.(20\d{6})\.(\d{6})\d*\.", name)
    return dt.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S") if m else None


def parse(content, posted):
    zf = zipfile.ZipFile(io.BytesIO(content))
    out = []
    for member in zf.namelist():
        if not member.lower().endswith(".csv"):
            continue
        for r in csv.DictReader(io.TextIOWrapper(zf.open(member), encoding="utf-8-sig")):
            r = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
            try:
                d = dt.datetime.strptime(r["deliverydate"], "%m/%d/%Y").date()
            except (KeyError, ValueError):
                continue
            if not (posted.date() <= d <= posted.date() + dt.timedelta(days=KEEP_DAYS - 1)):
                continue
            he = r.get("hourending", "").split(":")[0]
            total = r.get("systemtotal") or ""
            if not total:
                try:
                    total = f"{sum(float(r[z]) for z in ZONES):.1f}"
                except (KeyError, ValueError):
                    continue
            out.append([posted.isoformat(sep=" "), d.isoformat(), he, r.get("dstflag", ""),
                        r.get("model", ""), r.get("inuseflag", ""), total])
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    seen_path = os.path.join(OUT, "seen.txt")
    seen = set(open(seen_path).read().split()) if os.path.exists(seen_path) else set()
    files = [(n, d) for n, d in listing() if d not in seen]
    print(f"NP3-565-CD: {len(files)} new csv files")
    new_seen, rows_by_month = [], {}
    for name, doc in sorted(files, key=lambda x: x[0]):
        posted = posted_from_name(name)
        if posted is None:
            continue
        try:
            z = S.get(MIS_DOC, params={"doclookupId": doc}, timeout=120)
            z.raise_for_status()
            rows = parse(z.content, posted)
        except Exception as e:  # leave it unseen so the next run retries
            print(f"  skip {name}: {e}")
            continue
        rows_by_month.setdefault(posted.strftime("%Y-%m"), []).extend(rows)
        new_seen.append(doc)
    for month, rows in rows_by_month.items():
        path = os.path.join(OUT, f"np3565_{month}.csv.gz")
        fresh = not os.path.exists(path)
        buf = io.StringIO()
        w = csv.writer(buf)
        if fresh:
            w.writerow(["posted", "delivery_date", "he", "dst", "model", "in_use", "system_total"])
        w.writerows(rows)
        with gzip.open(path, "at") as f:  # appends a gzip member; readers see one CSV
            f.write(buf.getvalue())
        print(f"  {month}: +{len(rows)} rows")
    if new_seen:
        with open(seen_path, "a") as f:
            f.write("\n".join(new_seen) + "\n")
    print(f"archived {len(new_seen)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
