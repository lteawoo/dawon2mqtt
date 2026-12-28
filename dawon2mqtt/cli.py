import argparse
import json
import time
from pathlib import Path

from .service import configure, run


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "operation",
        choices=[
            "check",
            "serve",
            "status",
            "identify",
            "pair",
            "init-trial",
            "audit",
            "simulate",
            "dashboard",
            "backup",
            "restore",
            "profile",
            "discover",
            "cleanup",
        ],
    )
    p.add_argument("--directory", default="trial")
    p.add_argument("--host", default="192.168.43.1")
    p.add_argument("--device")
    p.add_argument("--firmware")
    p.add_argument("--broker")
    p.add_argument("--port", type=int, default=1883)
    p.add_argument("-c", "--config", type=Path, default=Path("config.json"))
    p.add_argument("--health", type=Path, default=Path("health.json"))
    p.add_argument("--state", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--mode", choices=["unknown", "total", "delta"], default="unknown")
    p.add_argument("--baseline")
    p.add_argument("--seconds", type=int, default=3600)
    p.add_argument("--size", type=int, default=2)
    p.add_argument("--demo", action="store_true")
    p.add_argument("--http-port", type=int, default=8766)
    p.add_argument("--setup-config", type=Path, help="allow reviewed local configuration edits")
    p.add_argument("--inventory", type=Path, help="trusted candidate list in adapter config format")
    p.add_argument(
        "--check-connections",
        action="store_true",
        help="check TCP/TLS at startup for configured brokers",
    )
    ui = p.add_mutually_exclusive_group()
    ui.add_argument("--ui-dir", type=Path, help="trusted dashboard folder with a single index.html")
    ui.add_argument(
        "--legacy", action="store_true", help="open the original dashboard and MQTT setup wizard"
    )
    p.add_argument("--apply-cleanup", action="store_true")
    args = p.parse_args()
    if args.operation in ("discover", "cleanup"):
        from .watch import cleanup, observe

        if args.operation == "discover":
            if not args.output or not 1 <= args.seconds <= 86400:
                p.error("choose --output and --seconds (1 to 86400)")
            observe(args.config, args.output, args.seconds)
        else:
            cleanup(args.config, args.apply_cleanup)
        return
    import sys

    from .meter import Meter
    from .protocol import profile
    from .tools import dashboard, simulate, snapshot, transfer

    if args.operation == "profile":
        if not args.device:
            p.error("provide model with --device")
        print(profile(args.device, args.firmware))
        return
    if args.operation == "audit":
        print(
            json.dumps(
                Meter().audit(
                    (json.loads(line) for line in sys.stdin if line.strip()),
                    args.mode,
                    args.baseline,
                )
            )
        )
        return
    if args.operation == "simulate":
        print(json.dumps(simulate(args.seconds, args.size)))
        return
    if args.operation == "dashboard":
        try:
            dashboard(
                args.health,
                args.http_port,
                args.demo,
                args.ui_dir,
                legacy=args.legacy,
                setup_config=args.setup_config,
                inventory=args.inventory,
                check_connections=args.check_connections,
            )
        except (ValueError, OSError) as exc:
            p.error(str(exc))
        return
    if args.operation in ("backup", "restore"):
        if not args.output:
            p.error("specify a new --output file")
        transfer(args.config, args.output, args.operation == "backup")
        return
    if args.operation == "init-trial":
        from .trial import create

        if not args.device:
            p.error("supply a device key")
        create(args.directory, args.device)
        return
    if args.operation in ("identify", "pair"):
        from .pair import setup

        try:
            setup(args)
        except (ValueError, OSError, EOFError):
            p.error(
                "Setup not confirmed. Check the device, firmware, AP and broker settings before retrying."
            )
        return
    if args.operation == "status":
        info = json.loads(args.health.read_text())
        print(json.dumps(snapshot(info), indent=2))
        if not (0 <= time.time() - info["at"] < 15 and info["source"] and info["destination"]):
            raise SystemExit(1)
        return
    cfg = json.loads(args.config.read_text(encoding="utf-8-sig"))
    devices = configure(cfg)
    if args.operation == "serve":
        paths = [
            args.config,
            args.health,
            args.state,
            *[
                Path(ep[k])
                for ep in (cfg["source"], cfg["destination"])
                for k in ("ca", "password_file")
                if ep.get(k)
            ],
        ]
        for path in (args.health, args.state):
            if path:
                paths.append(path.with_name(path.name + ".next"))
        resolved = [path.resolve() for path in paths if path]
        for path in (args.health, args.state):
            if path and (
                resolved.count(path.resolve()) != 1
                or resolved.count(path.with_name(path.name + ".next").resolve()) != 1
            ):
                p.error("health and state need distinct dedicated paths")
        run(cfg, args.health, args.state)
    else:
        print(
            json.dumps(
                {"devices": len(devices), "command_enabled": sum(d.control for d in devices)}
            )
        )


if __name__ == "__main__":
    main()
