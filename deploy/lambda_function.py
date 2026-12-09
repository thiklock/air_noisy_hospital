"""AWS Lambda entry point (Function URL, payload v2). Password-protected; refuses to serve without APP_PASSWORD."""
import base64
import hmac
import json
import os
import time

from flightnoise import cli

DEMO = os.environ.get("DEMO") == "1"
T0 = time.time()
_cfg = None
_cache = (0.0, None)


def cfg():
    global _cfg
    if _cfg is None:
        c = cli.load_config(None)
        c["home"].update(lat=float(os.environ["HOME_LAT"]), lon=float(os.environ["HOME_LON"]))
        c["ui"]["map"] = os.environ.get("MAP", "1") == "1"
        _cfg = c
    return _cfg


def resp(code, body, ctype="application/json", extra=None):
    h = {"Content-Type": ctype, "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    h.update(extra or {})
    return {"statusCode": code, "headers": h, "body": body}


def authed(headers) -> bool:
    pw = os.environ.get("APP_PASSWORD", "")
    if not pw:
        return False
    auth = headers.get("authorization", "")
    if not auth.startswith("Basic "):
        return False
    try:
        given = base64.b64decode(auth[6:]).decode()
    except Exception:
        return False
    return hmac.compare_digest(given.encode(), ("flight:" + pw).encode())


def rows():
    """Cache upstream ADS-B fetches for 4 s so several open tabs don't hammer the free API."""
    global _cache
    now = time.time()
    if _cache[1] is None or now - _cache[0] > 4:
        _cache = (now, cli.rows_json(cli.analyse(cli.fetch(cfg(), DEMO, T0), cfg())))
    return _cache[1]


def handler(event, context):
    http = event["requestContext"]["http"]
    method, path = http["method"], http["path"]
    if not authed({k.lower(): v for k, v in (event.get("headers") or {}).items()}):
        return resp(401, "Authentication required", "text/plain", {"WWW-Authenticate": 'Basic realm="flightnoise"'})
    if method == "GET" and path == "/":
        home = {**cfg()["home"], "map": cfg()["ui"]["map"]}
        return resp(200, cli.PAGE.replace("__HOME__", json.dumps(home)), "text/html; charset=utf-8")
    if method == "GET" and path == "/api":
        try:
            return resp(200, json.dumps(rows()))
        except Exception as e:
            return resp(502, json.dumps({"error": str(e)}))
    if method == "POST" and path == "/mark":
        if (event.get("headers") or {}).get("x-mark") != "1":  # custom header blocks cross-site form posts
            return resp(400, json.dumps({"error": "bad request"}))
        rec = cli.build_report(cfg(), DEMO, T0)
        table = os.environ.get("REPORTS_TABLE")
        if table:
            import boto3
            boto3.client("dynamodb").put_item(TableName=table, Item={
                "pk": {"S": "report"}, "ts": {"S": rec["ts"]}, "data": {"S": json.dumps(rec)}})
        return resp(200, json.dumps(rec))
    return resp(404, json.dumps({"error": "not found"}))
