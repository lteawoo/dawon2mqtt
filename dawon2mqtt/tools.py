import json
import secrets
import time
from functools import cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .onboarding import Sink, catalog
from .protocol import packet, profile
from .service import Adapter, configure
from .setup import Conflict, Setup
from .status import example_devices, public_status, unavailable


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


def simulate(seconds=3600, size=2, interval=None):
    if not 1 <= size <= 64 or not 1 <= seconds <= 604800:
        raise ValueError("invalid simulation size")
    if interval is not None and not 30 <= interval <= 86400:
        raise ValueError("simulation interval must be 30 to 86400 seconds")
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
    start = now = int(time.time()) - seconds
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
    for step, elapsed in enumerate(range(0, seconds + 1, interval or 30)):
        now = start + elapsed
        for i, d in enumerate(app.devices):
            if interval is None and i % 2 == 0 and 4 <= step % 100 < 90:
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
    now = start + seconds
    app.tick()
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


def dashboard_server(
    path,
    port,
    demo,
    ui_dir=None,
    *,
    legacy=False,
    setup_config=None,
    inventory=None,
    check_connections=False,
):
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
    setup = None
    if setup_config is not None:
        if demo or legacy or index == package / "index.html":
            raise ValueError("guided setup needs a built dashboard without --demo or --legacy")
        if path.resolve() == setup_config.resolve() or index.resolve() == setup_config.resolve():
            raise ValueError("use a dedicated setup configuration")
        setup = Setup(setup_config, inventory, check_connections)
    elif inventory is not None or check_connections:
        raise ValueError("--inventory and --check-connections require --setup-config")

    def read_report():
        if fixture is not None:
            return fixture
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc.pop("demo", None)
        return doc

    examples = cache(catalog)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def local(self, write=False):
            host = f"127.0.0.1:{self.server.server_port}"
            origins = self.headers.get_all("Origin", [])
            return (
                self.headers.get_all("Host") == [host]
                and (origins == ["http://" + host] or (not write and not origins))
                and self.headers.get("Sec-Fetch-Site") in (None, "same-origin", "none")
            )

        def send_json(self, body, code=200):
            self.respond(json.dumps(body, allow_nan=False).encode(), "application/json", code)

        def do_POST(self):
            if self.path != "/api/v1/setup":
                return self.send_error(501)
            if setup is None or not self.local(write=True):
                return self.send_json({"error": "forbidden"}, 403)
            tokens = self.headers.get_all("X-Setup-Token", [])
            if len(tokens) != 1 or not secrets.compare_digest(
                tokens[0].encode(), setup.token.encode()
            ):
                return self.send_json({"error": "forbidden"}, 403)
            if (
                self.headers.get_content_type() != "application/json"
                or self.headers.get("Transfer-Encoding")
                or len(self.headers.get_all("Content-Length", [])) != 1
            ):
                return self.send_json({"error": "invalid"}, 400)
            try:
                length = int(self.headers["Content-Length"])
                if not 0 < length <= 65536:
                    raise ValueError
                self.connection.settimeout(5)
                raw = self.rfile.read(length)
                if len(raw) != length:
                    raise ValueError
                result = setup.transact(json.loads(raw))
            except Conflict:
                return self.send_json({"error": "stale"}, 409)
            except OSError:
                return self.send_json({"error": "write_failed"}, 500)
            except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
                return self.send_json({"error": "invalid"}, 400)
            self.send_json(result)

        def do_GET(self):
            if not self.local():
                return self.send_error(403)
            if self.path == "/api/v1/onboarding":
                return self.send_json(examples())
            if self.path == "/api/v1/setup":
                return self.send_json(setup.snapshot() if setup else {"enabled": False})
            if self.path == "/":
                data = page
                kind = "text/html"
            elif self.path in ("/status", "/api/v1/status"):
                legacy = self.path == "/status"
                try:
                    doc = read_report()
                    body = snapshot(doc) if legacy else public_status(doc, demo=demo)
                    if demo and not legacy:
                        body["devices"].extend(example_devices(doc["at"]))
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
            self.respond(data, kind)

        def respond(self, data, kind, code=200):
            self.send_response(code)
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


def dashboard(
    path,
    port,
    demo,
    ui_dir=None,
    *,
    legacy=False,
    setup_config=None,
    inventory=None,
    check_connections=False,
):
    with dashboard_server(
        path,
        port,
        demo,
        ui_dir,
        legacy=legacy,
        setup_config=setup_config,
        inventory=inventory,
        check_connections=check_connections,
    ) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
