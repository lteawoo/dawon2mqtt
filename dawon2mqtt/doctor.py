"""Offline startup checks. Only fixed recovery text and counts leave this module."""

import os
from pathlib import Path

from .service import Adapter
from .setup import _INVALID, _check, _parse, _read


def distinct_paths(path, cfg, health, state):
    protected = [
        path,
        *(
            path.with_name(path.name + suffix)
            for suffix in (".setup.bak", ".brokers.json", ".lock")
        ),
        *(
            Path(ep[key])
            for ep in (cfg["source"], cfg["destination"])
            for key in ("ca", "password_file")
            if ep.get(key)
        ),
    ]
    outputs = [
        p
        for target in (health, state)
        if target
        for p in (target, target.with_name(target.name + ".next"))
    ]
    reserved = {p.resolve() for p in protected}
    for output in outputs:
        resolved = output.resolve()
        if (
            resolved in reserved
            or output.is_symlink()
            or (output.exists() and (not output.is_file() or output.stat().st_nlink > 1))
        ):
            return False
        reserved.add(resolved)
    return True


def diagnose(path, health, state=None):
    issues = {}
    report = {"ready": False, "offline": True, "issues": issues}
    try:
        cfg, devices = _parse(_read(path))
    except _INVALID:
        issues["config"] = "Check -c, JSON syntax, broker options and unique device keys."
        return report

    report.update(
        devices=len(devices),
        command_enabled=sum(d.control for d in devices),
        polling=sum(bool(d.poll) for d in devices),
        clock_replies=sum(d.sync_clock for d in devices),
    )
    for role in ("source", "destination"):
        endpoint = cfg[role]
        for key, hint in (
            ("password_file", "Use a readable, nonempty UTF-8 password file."),
            ("ca", "Choose a readable PEM file with trusted CA certificates."),
        ):
            if not endpoint.get(key):
                continue
            try:
                if not Path(endpoint[key]).is_file():
                    raise ValueError
                _check({key: endpoint[key]}, False)
            except _INVALID:
                issues[f"{role}.{key}"] = hint
    try:
        if not distinct_paths(path, cfg, health, state):
            raise ValueError
        for target in (health, state):
            if target and (
                not target.parent.is_dir() or not os.access(target.parent, os.W_OK | os.X_OK)
            ):
                raise ValueError
    except (*_INVALID, RuntimeError):
        issues["outputs"] = (
            "Use separate health and state files in writable directories. Reserve their .next paths."
        )
    else:
        if state and state.exists():
            try:
                Adapter(cfg, None, None).checkpoint(state, restore=True)
            except _INVALID:
                issues["state"] = (
                    "Keep this checkpoint for rollback. Restore the matching configuration or choose a new --state path."
                )
    report["ready"] = not issues
    return report
