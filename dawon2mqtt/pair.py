"""Local Wi-Fi setup for a spare plug in its own setup network."""

import getpass
import ipaddress
import json
import re
import socket
import sys
import time

from .protocol import KEY, profile


def supports_setup(model, firmware):
    return model == "B540_W" and profile(model, firmware) == "experimental"


def wait_for(sock, pattern):
    deadline = time.monotonic() + 12
    data = b""
    while time.monotonic() < deadline and len(data) < 16384:
        sock.settimeout(max(0.1, deadline - time.monotonic()))
        part = sock.recv(2048)
        if not part:
            break
        data += part
        match = re.search(pattern, data)
        if match:
            return match[1].decode("ascii")
    raise ConnectionError("plug did not confirm")


def identify(sock):
    sock.sendall(b"[DUT<-PC] START\n")
    sock.sendall(b"hello tcp SUCCESS_CONNECT\n")
    mac = wait_for(sock, rb"START_OK:([a-fA-F0-9:]{12,17})#").replace(":", "").lower()
    if not re.fullmatch("[a-f0-9]{12}", mac):
        raise ValueError("invalid device address")
    return mac


def provision(sock, expected, broker, port, ssid, password, key):
    if not KEY.fullmatch(expected) or not expected.startswith("DAWONDNS-B540_W-"):
        raise ValueError("only the B540_W profile supports setup")
    if not (
        re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]{0,110}", broker)
        and any(c.isalpha() for c in broker)
        and ".." not in broker
        and 1 <= port <= 65535
    ):
        raise ValueError("use a local DNS name for the broker")
    if (
        not 0 < len(ssid.encode()) <= 32
        or not 8 <= len(password.encode()) <= 63
        or not 12 <= len(key) <= 63
    ):
        raise ValueError("check Wi-Fi and broker field lengths")
    mac = identify(sock)
    if expected.split("-")[-1] != mac:
        raise ValueError("different plug, no settings sent")

    def transmit(message):
        sock.sendall((json.dumps(message, separators=(",", ":")) + "\n").encode("ascii"))
        response = json.loads(wait_for(sock, rb'(\{[^{}]*"respo(?:ne|nse)"[^{}]*\})'))
        if (
            response.get("respone", response.get("response")) != "OK"
            or response.get("mac", "").replace(":", "").lower() != mac
        ):
            raise ConnectionError("unconfirmed device response")

    transmit(
        {
            "ssid": ssid,
            "pass": password,
            "mac": mac,
            "company": "DAWONDNS",
            "model": "B540_W",
            "user_id": "local",
            "server_addr": broker,
            "api_server_addr": broker,
            "server_port": str(port),
            "api_server_port": "18080",
            "ssl_support": "no",
            "topic": "dwd",
            "mqtt_key": key,
            "lati": "0",
            "long": "0",
        }
    )
    transmit({"mac": mac, "command": "connectap"})


def setup(args):
    host = ipaddress.IPv4Address(args.host)
    if str(host) not in ("192.168.43.1", "192.168.4.1"):
        raise ValueError("select the plug access point")
    if args.operation == "identify":
        with socket.create_connection((str(host), 5000), timeout=5) as sock:
            print("Setup MAC:", identify(sock))
        return
    if not sys.stdin.isatty():
        raise ValueError("interactive setup required")
    key = KEY.fullmatch(args.device or "")
    if not key or not args.broker or not supports_setup(key[1], args.firmware):
        raise ValueError("set device, broker and supported firmware 1.01.24")
    print("Only use a spare, disconnected B540_W. This replaces Wi-Fi and server settings.")
    if input("Type the complete device key to confirm: ").strip() != args.device:
        raise ValueError("cancelled")
    ssid = input("2.4 GHz SSID: ")
    password = getpass.getpass("Wi-Fi password: ")
    key = getpass.getpass("Dedicated plug MQTT password: ")
    with socket.create_connection((str(host), 5000), timeout=5) as sock:
        provision(sock, args.device, args.broker, args.port, ssid, password, key)
    print("Settings accepted. Verify the broker connection and meter reports separately.")
