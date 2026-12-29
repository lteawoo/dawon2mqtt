"""Run against a wheel installed outside the checkout, with networking disabled."""

import json
import socket
import subprocess
import time
from contextlib import closing
from http.client import HTTPConnection
from importlib.resources import files


def get(port, path, expected_type):
    with closing(HTTPConnection("127.0.0.1", port, timeout=3)) as client:
        client.request("GET", path)
        response = client.getresponse()
        if response.status != 200 or response.headers.get_content_type() != expected_type:
            raise RuntimeError(f"Unexpected response for {path}: {response.status}")
        return response.read()


def verify():
    page = files("dawon2mqtt").joinpath("web", "dist", "index.html").read_bytes()
    if b"/api/v1/status" not in page or b"<script" not in page or b"<script src=" in page:
        raise RuntimeError("Expected a self-contained management dashboard")
    with socket.socket() as local:
        local.bind(("127.0.0.1", 0))
        port = local.getsockname()[1]
    command = ["dawon2mqtt", "dashboard", "--demo", "--http-port", str(port)]
    with subprocess.Popen(command, stdin=subprocess.DEVNULL) as server:
        try:
            deadline = time.monotonic() + 15
            while True:
                if server.poll() is not None:
                    raise RuntimeError("Dashboard failed to start")
                try:
                    actual = get(port, "/", "text/html")
                    break
                except ConnectionRefusedError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Dashboard startup timed out") from None
                    time.sleep(0.1)
            if actual != page:
                raise RuntimeError("Dashboard did not serve the bundled HTML")
            models = json.loads(get(port, "/api/v1/onboarding", "application/json"))["models"]
            if (
                models["B530_W"]["setup"] is not None
                or not models["B540_W"]["setup"]["passed"]
                or not all(
                    ex["passed"] for item in models.values() for ex in item["exercises"].values()
                )
            ):
                raise RuntimeError("Unexpected offline onboarding results")
            data = json.loads(get(port, "/api/v1/status", "application/json"))
            if (
                data["schema"] != 1
                or data["product"] != "dawon"
                or data["demo"] is not True
                or data["stale"]
                or not data["devices"]
            ):
                raise RuntimeError("Unexpected demo status")
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()


if __name__ == "__main__":
    verify()
