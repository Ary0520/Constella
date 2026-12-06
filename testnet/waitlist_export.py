#!/usr/bin/env python3
"""Download the launch list (step 17) as CSV for the owner.

    python testnet/waitlist_export.py [OUT.csv]   (default ~/constella-waitlist.csv)

The token comes from ~/.config/constella/testnet/keys.json. Prints counts only:
emails stay in the CSV, never in the terminal or logs.
"""
import collections, csv, io, json, os, sys, urllib.request
from pathlib import Path

URL = "https://constella-services-production.up.railway.app/relayer/waitlist/export"
token = json.loads(Path(os.path.expanduser("~/.config/constella/testnet/keys.json")).read_text())["waitlist_admin_token"]
req = urllib.request.Request(URL, headers={"Authorization": token, "User-Agent": "constella-owner"})
text = urllib.request.urlopen(req, timeout=30).read().decode()
out = Path(sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/constella-waitlist.csv"))
out.write_text(text); os.chmod(out, 0o600)
rows = list(csv.DictReader(io.StringIO(text)))
print(f"{len(rows)} sign-ups -> {out}")
for col in ("who", "purpose", "amount", "country"):
    print(f"  {col}: " + ", ".join(f"{k or '-'} {v}" for k, v in collections.Counter(r[col] for r in rows).most_common()))
