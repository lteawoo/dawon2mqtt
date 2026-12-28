import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .protocol import packet, profile
from .service import Adapter, configure
from .status import public_status, unavailable


def transfer(source, target, backup):
    doc = json.loads(source.read_text(encoding="utf-8-sig"))
    if backup:
        configure(doc)
        doc = {"schema": 1, "config": doc}
    else:
        if doc["schema"] != 1:
            raise ValueError("unsupported backup")
        doc = doc["config"]
        configure(doc)
    with target.open("x", encoding="utf8") as handle:
        target.chmod(0o600)
        json.dump(doc, handle, indent=2, ensure_ascii=False)


class Sink:
    def publish(self, *args, **kwargs):
        return self

    rc = 0

    def subscribe(self, *args, **kwargs):
        pass


def simulate(seconds=3600, size=2):
    if not 1 <= size <= 64 or not 1 <= seconds <= 604800:
        raise ValueError("invalid simulation size")
    cfg = {
        "instance": "demo",
        "source": {"host": "localhost", "port": 1883},
        "destination": {"host": "localhost", "port": 1884},
        "devices": [
            {
                "alias": f"plug_{i + 1}",
                "key": f"DAWONDNS-B{530 if i % 2 == 0 else 540}_W-{i + 1:012x}",
                "name": f"Plug {i + 1}",
                "ttl": 600,
            }
            for i in range(size)
        ],
    }
    now = int(time.time()) - seconds
    app = Adapter(cfg, Sink(), Sink(), lambda: now)
    app.connect(app.src)
    app.connect(app.dst)
    for i, d in enumerate(app.devices):
        version = "2.01.58" if i % 2 == 0 else "1.01.24"
        app.message(
            app.src,
            d.rx + "register/json",
            packet(
                1, "rg", [{"n": "/3/0/1", "sv": d.model}, {"n": "/3/0/3", "sv": version}]
            ).encode(),
        )
    for step in range(seconds // 30 + 1):
        for i, d in enumerate(app.devices):
            if i % 2 == 0 and 4 <= step % 100 < 90:
                continue
            values = {
                "11": (step * 7 + i) % 180,
                "31": "true",
                "1": 221,
                "2": 0.8,
                "3": 0.92,
                "21": step,
            }
            payload = packet(
                step, "n", [{"n": "/100/0/" + k, "sv": v, "ti": now} for k, v in values.items()]
            ).encode()
            topic = d.rx + "notify/json"
            app.message(app.src, topic, payload)
            if step % 10 == 0:
                app.message(app.src, topic, payload, duplicate=True)
        app.tick()
        if step % 400 == 399:
            app.disconnect(app.dst)
            app.connect(app.dst)
        now += 30
    now -= 30
    return app.status() | {"demo": True}


def snapshot(doc):
    alive = doc.get("demo") or 0 <= time.time() - doc["at"] < 15
    for dev in doc["devices"].values():
        if not doc.get("demo"):
            elapsed = max(0, int(time.time() - doc["at"]))
            for k in dev["age_s"]:
                dev["age_s"][k] += elapsed
                if dev["age_s"][k] >= dev["ttl"] and k in dev["current"]:
                    dev["current"].remove(k)
                    dev["values"].pop(k, None)
                    dev["bridge"].pop("switch" if k == "relay" else k, None)
                    if k == "relay":
                        dev["writable"] = False
        if not alive:
            dev.update(values={}, current=[], bridge={}, writable=False)
        dev["diagnosis"] = (
            "stopped"
            if not alive
            else "broker"
            if not doc["source"]
            else "conflict"
            if dev["model_conflict"]
            else "waiting"
            if not dev["received"]
            else "expired"
            if not dev["current"]
            else "partial"
            if "power" not in dev["current"]
            else "ok"
        )
        dev["profile"] = profile(dev["model"], dev["firmware"])
    if not alive:
        doc.update(source=False, destination=False)
    return doc


def dashboard_server(path, port, demo, ui_dir=None, *, legacy=False):
    fixture = simulate() if demo else None
    package = Path(__file__).parent
    bundled = package / "web" / "dist" / "index.html"
    if ui_dir is not None:
        index = ui_dir / "index.html"
    elif legacy or not bundled.is_file():
        index = package / "index.html"
    else:
        index = bundled
    if index.is_symlink() or not index.is_file():
        raise ValueError("dashboard requires a trusted regular index.html")
    page = index.read_bytes()

    def read_report():
        if fixture is not None:
            return fixture
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc.pop("demo", None)
        return doc

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.headers.get(
                "Host"
            ) != f"127.0.0.1:{self.server.server_port}" or self.headers.get(
                "Sec-Fetch-Site"
            ) not in (None, "same-origin", "none"):
                return self.send_error(403)
            if self.path == "/":
                data = page
                kind = "text/html"
            elif self.path in ("/status", "/api/v1/status"):
                legacy = self.path == "/status"
                try:
                    doc = read_report()
                    body = snapshot(doc) if legacy else public_status(doc, demo=demo)
                    data = json.dumps(body, allow_nan=False).encode()
                except (
                    OSError,
                    KeyError,
                    ValueError,
                    TypeError,
                    AttributeError,
                    OverflowError,
                    RecursionError,
                ) as exc:
                    if legacy:
                        return self.send_error(503)
                    status = "waiting" if isinstance(exc, FileNotFoundError) else "error"
                    data = json.dumps(unavailable(status)).encode()
                kind = "application/json"
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
            )
            self.end_headers()
            self.wfile.write(data)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def dashboard(path, port, demo, ui_dir=None, *, legacy=False):
    with dashboard_server(path, port, demo, ui_dir, legacy=legacy) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
