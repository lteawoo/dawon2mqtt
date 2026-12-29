"""Local, add-only configuration transactions. Never send MQTT commands."""

import base64
import hashlib
import json
import os
import secrets
import socket
import ssl
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from .connections import change, edit_request
from .connections import options as broker_options
from .protocol import KEY
from .service import configure

_INVALID = (OSError, TypeError, KeyError, AttributeError, ValueError, OverflowError, RecursionError)
_LIMIT = 512 * 1024


def _read(path, limit=_LIMIT):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("not a regular file")
    try:
        with path.open("rb") as f:
            data = f.read(limit + 1)
    except FileNotFoundError:
        return None
    if len(data) > limit:
        raise ValueError("file too large")
    return data


def _write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            if os.name == "posix" and path.suffix == ".json" and path.exists():
                # Preserve reader access for an existing collector under another account.
                info = path.stat()
                if info.st_uid != os.geteuid():
                    raise PermissionError("run setup as the configuration owner")
                if info.st_gid != os.fstat(tmp.fileno()).st_gid:
                    os.fchown(tmp.fileno(), -1, info.st_gid)
                os.fchmod(tmp.fileno(), info.st_mode & 0o666)
            os.fsync(tmp.fileno())
            tmp.close()
            os.replace(temp, path)
        finally:
            tmp.close()
            temp.unlink(missing_ok=True)


def _digest(*chunks):
    return hashlib.sha256(
        b"".join(b"-" if part is None else hashlib.sha256(part).digest() for part in chunks)
    ).hexdigest()


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate setting")
    return obj


def _parse(raw):
    obj = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    devices = configure(obj)
    for key in ("source", "destination"):
        endpoint = obj[key]
        if not isinstance(endpoint["host"], str) or not endpoint["host"].strip():
            raise ValueError("invalid host")
    return obj, devices


def inventory_data(raw):
    data = json.loads(raw, object_pairs_hook=_unique)
    if data.get("scan") != 1:
        return (*_parse(raw), {}, 0)
    cfg = data["config"]
    versions = data["versions"]
    unsupported = data["unsupported"]
    if type(unsupported) != int or not 0 <= unsupported <= 256 or not isinstance(versions, dict):
        raise ValueError("invalid inventory")
    from .protocol import VERSION

    if not all(isinstance(v, str) and VERSION.fullmatch(v) for v in versions.values()):
        raise ValueError("invalid firmware")
    if not cfg["devices"]:
        return None, [], {}, unsupported
    return (*_parse(json.dumps(cfg).encode()), versions, unsupported)


def _brokers(cfg):
    return {k: cfg[k] for k in ("source", "destination")}


def _check(endpoint, probe):
    context = None
    if endpoint.get("ca"):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_verify_locations(cafile=endpoint["ca"])
    if endpoint.get("password_file"):
        file = Path(endpoint["password_file"])
        if not file.is_file() or not file.read_text(encoding="utf8").strip():
            raise ValueError("missing credentials")
    if probe:
        host = endpoint["host"]
        with socket.create_connection((host, endpoint["port"]), timeout=1.5) as conn:
            if context:
                with context.wrap_socket(conn, server_hostname=host):
                    pass


def _probe(config):
    # Bound wall time even if platform DNS resolution stalls. Only invoked at CLI startup.
    reached = set()

    def connect(key):
        try:
            _check(config[key], True)
        except _INVALID:
            return
        reached.add(key)

    workers = [
        threading.Thread(target=connect, args=(key,), daemon=True)
        for key in ("source", "destination")
    ]
    until = time.monotonic() + 3
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(max(0, until - time.monotonic()))
    return frozenset(reached)


class Conflict(Exception):
    """An earlier view or review is no longer current."""


class Setup:
    def __init__(self, target, inventory=None, check_connections=False):
        self.target = Path(target).absolute()
        self.inventory = Path(inventory).absolute() if inventory else None
        self.backup = self.target.with_name(self.target.name + ".setup.bak")
        self.lockfile = self.target.with_name(self.target.name + ".lock")
        if (
            not self.target.parent.is_dir()
            or self.target.suffix != ".json"
            or self.inventory
            and self.inventory.resolve()
            in {p.resolve() for p in (self.target, self.backup, self.lockfile)}
        ):
            raise ValueError("select a separate .json target in an existing private directory")
        self.lock = threading.Lock()
        self.token = secrets.token_hex(32)
        self.review = None
        self.probe = None
        if check_connections:
            path = self.target if self.target.exists() else self.inventory
            if path is None:
                raise ValueError("no broker configuration")
            try:
                raw = _read(path)
                cfg = inventory_data(raw)[0] if path == self.inventory else _parse(raw)[0]
                if not cfg:
                    raise ValueError("no candidates")
            except _INVALID:
                raise ValueError("unable to check broker settings") from None
            self.probe = (_brokers(cfg), _probe(cfg))

    @contextmanager
    def writing(self):
        try:
            lock = os.open(self.lockfile, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            raise Conflict from None
        try:
            yield
        finally:
            os.close(lock)
            self.lockfile.unlink()

    def _inspect(self):
        checks = {}
        current, inventory, backup = None, None, None
        cfg = None
        devices = {}
        existing = set()
        versions = {}
        unsupported = 0
        drifts = {}
        try:
            current = _read(self.target)
            if current is not None:
                cfg, configured = _parse(current)
                devices = {d.alias: d for d in configured}
                existing = set(devices)
            checks["config"] = "ok" if cfg else "warning"
        except _INVALID:
            checks["config"] = "error"
        try:
            if self.inventory:
                inventory = _read(self.inventory)
                template, options, versions, unsupported = inventory_data(inventory)
                if template and cfg is None:
                    cfg = {**template, "devices": []}
                keys = {d.key.split("-")[-1].lower(): d for d in devices.values()}
                for d in options:
                    prior = keys.get(d.key.split("-")[-1].lower())
                    if prior:
                        if prior.model != d.model:
                            drifts[prior.alias] = "changed"
                        if d.alias in versions:
                            versions[prior.alias] = versions[d.alias]
                        continue
                    if d.alias in devices:
                        raise ValueError("conflicting alias")
                    devices[d.alias] = d
            checks["inventory"] = "ok" if self.inventory else "warning" if cfg else "error"
        except _INVALID:
            checks["inventory"] = "error"
        if current is None and not self.inventory and cfg is None:
            checks["inventory"] = "warning"
            cfg = {"instance": "dawon", "devices": []}
        if cfg and "source" in cfg:
            for key in ("source", "destination"):
                try:
                    _check(cfg[key], False)
                    checks[key] = "ok"
                except _INVALID:
                    checks[key] = "error"
                if self.probe:
                    checks[key + "_network"] = (
                        "ok"
                        if self.probe[0] == _brokers(cfg) and key in self.probe[1]
                        else "warning"
                    )
        restore = False
        before = None
        try:
            backup = _read(self.backup, _LIMIT * 2)
            if backup is not None and current is not None and checks["config"] == "ok":
                entry = json.loads(backup)
                if entry["before"] is not None:
                    before = base64.b64decode(entry["before"], validate=True)
                    _parse(before)
                restore = entry["digest"] == _digest(before, current)
                if not restore:
                    checks["backup"] = "warning"
        except _INVALID:
            checks["backup"] = "error"
        profiles, profile_raw = broker_options(self.target, ("source", "destination"), checks)
        view = {
            "profiles": profiles,
            "unsupported": unsupported,
            "enabled": True,
            "token": self.token,
            "revision": _digest(current, inventory, backup, profile_raw),
            "can_restore": restore,
            "checks": [{"id": k, "status": v} for k, v in checks.items()],
            "devices": [
                {
                    "id": d.alias,
                    "firmware": versions.get(d.alias),
                    "drift": drifts.get(d.alias),
                    "name": d.alias if KEY.search(d.name) else d.name,
                    "origin": "mqtt",
                    "model": d.model.replace("_", "-"),
                    "kind": d.spec.kind,
                    "fields": list(d.spec.by_key),
                    "selected": d.alias in existing,
                }
                for d in devices.values()
            ],
        }
        return view, cfg, devices, current, before

    def snapshot(self):
        with self.lock:
            return self._inspect()[0]

    def transact(self, request):
        if isinstance(request, dict) and request.get("action") == "create_profile":
            from .connections import create_profile

            with self.lock, self.writing():
                if request.get("revision") != self._inspect()[0]["revision"]:
                    raise Conflict
                create_profile(self.target, ("source", "destination"), request)
                self.review = None
                return self._inspect()[0]
        remove, profile = edit_request(request)
        action = request["action"]
        rows = request["devices"]
        if action not in ("review", "apply", "restore") or not isinstance(rows, list):
            raise ValueError("invalid action")
        with self.lock:
            view, cfg, devices, current, before = self._inspect()
            if request["revision"] != view["revision"]:
                raise Conflict
            if action == "restore":
                if rows or not view["can_restore"]:
                    raise ValueError("nothing to restore")
                output = before
            else:
                if (
                    not (rows or remove or profile)
                    or not cfg
                    or any(
                        c["status"] == "error"
                        and not (profile and c["id"] in ("source", "destination"))
                        for c in view["checks"]
                    )
                ):
                    raise ValueError("check configuration")
                selected = {d["id"] for d in view["devices"] if d["selected"]}
                if not set(remove) <= selected:
                    raise ValueError("unknown removal")
                cfg["devices"] = [d for d in cfg["devices"] if d["alias"] not in remove]
                change(self.target, ("source", "destination"), cfg, profile)
                for row in rows:
                    if (
                        not isinstance(row, dict)
                        or set(row) != {"id", "fields"}
                        or row["id"] in selected
                        or row["id"] not in devices
                        or not isinstance(row["fields"], list)
                        or sorted(row["fields"]) != sorted(devices[row["id"]].spec.by_key)
                    ):
                        raise ValueError("invalid device")
                    d = devices[row["id"]]
                    selected.add(d.alias)
                    cfg["devices"].append(
                        {
                            "name": d.name,
                            "alias": d.alias,
                            "key": d.key,
                            "ttl": d.ttl,
                            **({"topic_model": d.topic_model} if d.topic_model else {}),
                            **(
                                {"expected_firmware": d.expected_firmware}
                                if d.expected_firmware
                                else {}
                            ),
                        }
                    )
                configure(cfg)
                for role in ("source", "destination"):
                    _check(cfg[role], False)
                output = (
                    json.dumps(cfg, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
                ).encode()
                if len(output) > _LIMIT:
                    raise ValueError("configuration too large")
                fingerprint = _digest(view["revision"].encode(), output)
                if action == "review":
                    self.review = (fingerprint, time.monotonic() + 300)
                    return {
                        **view,
                        "plan": {
                            "added": len(rows),
                            "removed": len(remove),
                            "total": len(cfg["devices"]),
                            "entities": sum(len(d.spec.by_key) for d in configure(cfg)),
                        },
                    }
                if (
                    not self.review
                    or self.review[0] != fingerprint
                    or time.monotonic() > self.review[1]
                ):
                    raise Conflict
            with self.writing():
                latest = self._inspect()[0]
                if latest != view:
                    raise Conflict
                if action == "apply":
                    previous_backup = _read(self.backup, _LIMIT * 2)
                    record = {
                        "before": base64.b64encode(current).decode()
                        if current is not None
                        else None,
                        "digest": _digest(current, output),
                    }
                    _write(self.backup, json.dumps(record).encode())
                    try:
                        _write(self.target, output)
                    except OSError:
                        if previous_backup is None:
                            self.backup.unlink()
                        else:
                            _write(self.backup, previous_backup)
                        raise
                elif output is None:
                    self.target.unlink()
                else:
                    _write(self.target, output)
                if action == "restore":
                    self.backup.unlink()
                self.review = None
                return self._inspect()[0]
