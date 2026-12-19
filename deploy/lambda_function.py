"""AWS Lambda entry point (Function URL, payload v2). Password-protected; refuses to serve without APP_PASSWORD."""
import os

from flightnoise import cli
from flightnoise.web import App, dynamodb_saver

_app = None


def app() -> App:
    global _app
    if _app is None:
        cfg = cli.load_config(None)
        cfg["home"].update(lat=float(os.environ["HOME_LAT"]), lon=float(os.environ["HOME_LON"]))
        cfg["ui"]["map"] = os.environ.get("MAP", "1") == "1"
        table = os.environ.get("REPORTS_TABLE")
        # An empty password never authenticates anyone: fail closed.
        _app = App(cfg, os.environ.get("DEMO") == "1", os.environ.get("APP_PASSWORD") or "\0unset",
                   dynamodb_saver(table) if table else None)
    return _app


def handler(event, context):
    http = event["requestContext"]["http"]
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    status, hdrs, body = app().respond(http["method"], http["path"], headers, http.get("sourceIp"))
    return {"statusCode": status, "headers": hdrs, "body": body.decode()}
