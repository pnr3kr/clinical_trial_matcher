"""Local web interface (spec section 11, build stage 5).

  python3 app.py           # live: calls the model on each match (needs the API key in .env)
  python3 app.py --mock    # no API calls; uses reference.py so you can click around for free

Then open http://localhost:8000 in a browser. Only the person running it can see it.
Nothing here contacts employees: Accept and Ask for more info are only recorded in logs/pm_actions.jsonl.
"""
import argparse
import json
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import runner

ROOT = Path(__file__).parent
STATIC = ROOT / "static"
PM_LOG = ROOT / "logs" / "pm_actions.jsonl"
ARGS = None


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(STATIC), **kw)

    def log_message(self, fmt, *args):  # keep the terminal quiet except for errors
        if args and str(args[1]).startswith(("4", "5")):
            super().log_message(fmt, *args)

    def _json(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")

    def do_GET(self):
        if self.path == "/api/config":
            roles, employees = runner.load_data()
            return self._json(200, {
                "roles": list(roles.values()), "n_employees": len(employees),
                "people": {e["employee_id"]: e["first_name"] for e in employees},
                "mode": "mock" if ARGS.mock else "live", "model": runner.MODEL, "effort": runner.EFFORT,
                "default_weights": {"skills": 40, "availability": 30, "past_work": 30},
            })
        return super().do_GET()

    def do_POST(self):
        try:
            body = self._body()
            if self.path == "/api/match":
                _, employees = runner.load_data()
                out, rec = runner.run(body["role"], employees, body.get("corrections") or None,
                                      body.get("previous"), mock=ARGS.mock, tag="interface")
                return self._json(200, {"output": out, "run": rec})
            if self.path == "/api/log":
                PM_LOG.parent.mkdir(exist_ok=True)
                entry = {"timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"), **body}
                with PM_LOG.open("a") as f:
                    f.write(json.dumps(entry) + "\n")
                return self._json(200, {"ok": True})
            return self._json(404, {"error": "not found"})
        except Exception as e:  # show the problem in the page instead of hanging
            return self._json(500, {"error": f"{type(e).__name__}: {e}"})


def main():
    global ARGS
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mock", action="store_true", help="use reference.py instead of the model")
    ap.add_argument("--port", type=int, default=8000)
    ARGS = ap.parse_args()
    runner.load_env()
    server = ThreadingHTTPServer(("127.0.0.1", ARGS.port), Handler)
    print(f"Staffing Matcher ({'MOCK' if ARGS.mock else 'live: ' + runner.MODEL}) at http://localhost:{ARGS.port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
