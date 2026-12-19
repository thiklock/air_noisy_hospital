#!/usr/bin/env python3
"""Who has visited (and who has been scanning) the site? Reads Cloud Run request logs.

  python3 deploy/visitors_report.py                     # public service, last 7 days
  python3 deploy/visitors_report.py --days 1 --service flightnoise
  FLIGHTNOISE_MY_IPS="203.0.113.5,2001:db8::1" python3 deploy/visitors_report.py   # mark your own addresses

Needs gcloud logged in with log read access. Groups are heuristics: see flightnoise/visitors.py.
"""
import argparse
import datetime as dt
import json
import os
import socket
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from flightnoise import crawlers, visitors  # noqa: E402


def crawler_report(a, by, mine, rdns) -> int:
    """Look up forward DNS for every address that claims to be a known crawler, then print behaviour per crawler."""
    forward: dict[str, set[str]] = {}
    if not a.no_rdns:
        socket.setdefaulttimeout(3)
        for ip, reqs in by.items():
            if ip in mine or not any(crawlers.claimed(q["ua"]) for q in reqs):
                continue
            if ip not in rdns:
                try:
                    rdns[ip] = socket.gethostbyaddr(ip)[0]
                except OSError:
                    continue
            try:
                forward[ip] = {x[4][0] for x in socket.getaddrinfo(rdns[ip], None)}
            except OSError:
                pass
    rows = crawlers.behaviour({ip: q for ip, q in by.items() if ip not in mine}, rdns, forward)
    if a.json:
        print(json.dumps(rows, default=lambda o: dict(o) if hasattr(o, "items") else list(o), indent=1))
        return 0
    if not rows:
        print(f"{a.service}: no crawler or link-preview user agents in the last {a.days:g} day(s).")
        return 0
    print(f"{a.service}: crawler behaviour, last {a.days:g} day(s) (UTC). 'verified' = reverse DNS and forward DNS both match the operator.\n")
    mark = {"verified": "VERIFIED", "spoofed": "SPOOFED (claims a name it cannot prove)",
            "unverifiable": "unverifiable (operator publishes IP lists only)", "mixed": "MIXED (some addresses fail the check)"}
    for r in rows:
        print(f"== {r['name']}: {r['n']} requests from {len(r['ips'])} address(es), {r['first'][:16]} to {r['last'][:16]}")
        print(f"   identity: {mark[r['identity']]}")
        print(f"   robots.txt: fetched {r['robots']}x" + ("" if r["read_robots_first"] else "  (never asked for it)")
              + ("; OBEYS it" if r["obeys_robots"] else "; IGNORES it: " + ", ".join(f"{p} x{n}" for p, n in r["ignored_robots"].items())))
        print("   per day: " + ", ".join(f"{d[5:]} x{n}" for d, n in sorted(r["days"].items())))
        print("   fetched: " + (", ".join(f"{p} x{n}" for p, n in r["paths"].most_common(6)) or "-"))
        print("   status codes: " + ", ".join(f"{s} x{n}" for s, n in sorted(r["status"].items(), key=lambda x: str(x[0]))))
        for ip, ident in list(r["ips"].items())[:4]:
            print(f"   {ip}  {rdns.get(ip) or '-'}  [{ident}]")
        print(f"   agent: {r['uas'].most_common(1)[0][0]}\n")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=os.environ.get("GCP_PROJECT") or subprocess.run(
        ["gcloud", "config", "get-value", "project"], capture_output=True, text=True).stdout.strip())
    ap.add_argument("--service", default="flightnoise-public")
    ap.add_argument("--days", type=float, default=7)
    ap.add_argument("--limit", type=int, default=5000)
    ap.add_argument("--mine", default=os.environ.get("FLIGHTNOISE_MY_IPS", ""), help="comma-separated addresses that are yours")
    ap.add_argument("--no-rdns", action="store_true", help="skip reverse DNS lookups")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--crawlers", action="store_true", help="crawler behaviour: real identity, paths, robots.txt compliance, visits per day")
    a = ap.parse_args()
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=a.days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    flt = f'resource.type="cloud_run_revision" AND resource.labels.service_name="{a.service}" AND httpRequest.requestUrl:* AND timestamp>="{since}"'
    r = subprocess.run(["gcloud", "logging", "read", flt, "--project", a.project, "--limit", str(a.limit), "--format=json"],
                       capture_output=True, text=True)
    if r.returncode:
        print(r.stderr.strip(), file=sys.stderr)
        return 1
    by = visitors.parse(json.loads(r.stdout or "[]"))
    mine = {x.strip() for x in a.mine.split(",") if x.strip()}
    rdns: dict[str, str] = {}
    if not a.no_rdns:
        socket.setdefaulttimeout(3)
        for ip in by:
            if ip not in mine and not all(q["ua"].startswith("Google-Cloud-Scheduler") for q in by[ip]):
                try:
                    rdns[ip] = socket.gethostbyaddr(ip)[0]
                except OSError:
                    pass
    if a.crawlers:
        return crawler_report(a, by, mine, rdns)
    rows = visitors.summarize(by, mine, rdns)
    if a.json:
        print(json.dumps(rows, default=list, indent=1))
        return 0
    total = sum(v["n"] for v in rows)
    print(f"{a.service}: {total} requests from {len(rows)} addresses in the last {a.days:g} day(s) (times are UTC)\n")
    by_group = {}
    for v in rows:
        by_group.setdefault(v["group"], []).append(v)
    for g in visitors.ORDER:
        vs = by_group.get(g, [])
        if vs:
            print(f"{g:24} {len(vs):3} addresses  {sum(v['n'] for v in vs):5} requests")
    flagged = by_group.get("probe", [])
    print("\n" + ("ATTENTION: probing for sensitive files detected, see below." if flagged else "No probing for sensitive files or admin pages found."))
    for g in visitors.ORDER:
        if g in ("scheduler",) or g not in by_group:
            continue
        print(f"\n== {g}")
        for v in by_group[g]:
            paths = ", ".join(f"{m} {p} {s} x{n}" for (m, p, s), n in sorted(v["paths"].items(), key=lambda x: -x[1])[:5])
            print(f"{v['ip']}  {v['first'][11:19]}-{v['last'][11:19]}  n={v['n']}  {v['rdns'] or '-'}\n    {'; '.join(v['why'])}\n    {paths}\n    {v['ua'][0][0] if v['ua'] else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
