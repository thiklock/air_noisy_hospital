# flightnoise

Checks which aircraft are about to pass over your home and estimates how loud they'll be.

## How it works
1. Pull live ADS-B traffic around home (adsb.fi (default; adsb.lol and airplanes.live also supported), no API key).
2. Extrapolate each aircraft in a straight line, finding its closest point of approach (CPA).
3. Estimate outdoor dBA at CPA from aircraft class, distance and absorption (heuristic, tunable).
4. Classify as quiet / noticeable / loud, print a table, log events to `flights.jsonl`, and in
   `watch` mode raise a desktop notification.

## Use
```bash
cp config.example.toml config.toml   # put your own lat/lon in; config.toml stays local
python3 -m flightnoise check --demo --lat -23.5 --lon -46.6   # offline synthetic traffic
python3 -m flightnoise check         # one live snapshot
python3 -m flightnoise watch         # poll every 15 s, notify on noticeable/loud
python3 -m unittest discover -s tests -t .
```

## Privacy
Live queries send your coordinates (rounded to 4 decimals) to the chosen ADS-B provider.
Nothing is geocoded, and the address itself is never stored.

## Known limits / next steps
- Straight-line prediction only; no use of runway/approach procedures.
- dBA levels are ballpark. Calibrate with `[levels]` overrides after comparing against what you hear.
- Add: a phone microphone or sound-meter log to fit the model, quiet hours, a daily summary,
  Telegram/ntfy push, and a timeline of historical flight patterns from `flights.jsonl`.

## Docker
```bash
docker build -t flightnoise .
docker run --rm -p 127.0.0.1:8765:8765 -v "$PWD/config.toml:/app/config.toml:ro" flightnoise   # http://localhost:8765
```
Add `--demo` after `serve` for synthetic traffic. Keep the port bound to 127.0.0.1: the local server has no password.

## Deploy to AWS (about $0/month)
The same repo builds an AWS Lambda container image (`--target lambda`), pushed to ECR and served from a
password-protected Function URL, with DynamoDB for saved reports. Install Docker and AWS CLI v2, run
`aws configure`, then:
```bash
APP_PASSWORD="a-strong-password" ./deploy/deploy.sh   # prints the URL; user name is "flight"
./deploy/teardown.sh                                  # removes everything, including saved reports
```
The deployed copy holds your coordinates as Lambda env vars in your own AWS account.
