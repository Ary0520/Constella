#!/usr/bin/env python3
"""Delete one person from the launch list on request (step 17): python testnet/waitlist_delete.py EMAIL"""
import json, os, sys, urllib.request
from pathlib import Path
token = json.loads(Path(os.path.expanduser("~/.config/constella/testnet/keys.json")).read_text())["waitlist_admin_token"]
req = urllib.request.Request("https://constella-services-production.up.railway.app/relayer/waitlist/delete",
                             data=json.dumps({"email": sys.argv[1]}).encode(),
                             headers={"Authorization": token, "Content-Type": "application/json", "User-Agent": "constella-owner"})
print(json.load(urllib.request.urlopen(req, timeout=30)))
