import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


def post_json(url: str, payload: dict) -> None:
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=5) as response:
        print(response.status, response.read().decode("utf-8"))


def main() -> int:
    base_url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
    events = json.loads(Path("sample-data/outage.json").read_text(encoding="utf-8"))
    for i in range(120):
        event = dict(events[i % len(events)])
        event["timestamp"] = datetime.now(timezone.utc).isoformat()
        event["payload"] = {**event.get("payload", {}), "sample_sequence": i}
        post_json(f"{base_url}/api/signals", event)
        time.sleep(0.02)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
