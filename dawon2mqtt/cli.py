import argparse
import json
import time
from pathlib import Path

from .onboarding import PATHS, SCENARIOS, guidance, rehearse, rehearse_setup
from .service import configure, run


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "operation",
        choices=[
            "check",
            "doctor",
            "migration",
            "setup-check",
            "protocol-check",
            "counter-check",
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
            "onboard",
            "discover",
            "cleanup",
        ],
    )
    p.add_argument("--directory", default="trial")
    p.add_argument("--replies", type=Path, help="sanitized setup replies for offline setup-check")
    p.add_argument("--host", default="192.168.43.1")
    p.add_argument("--device")
    p.add_argument("--firmware")
    p.add_argument(
        "--topic-model", choices=["B5X"], help="optional shared namespace for a versioned trial"
    )
    p.add_argument("--path", choices=PATHS, help="offline onboarding context")
    p.add_argument("--scenario", choices=(*SCENARIOS, "setup"), help="offline exercise")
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
    p.add_argument(
        "--interval", type=int, help="simulate at a fixed interval in seconds (30 to 86400)"
    )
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
    if args.topic_model and args.operation != "init-trial":
        p.error("--topic-model requires init-trial")
    if args.replies and args.operation != "setup-check":
        p.error("--replies requires setup-check")
    if args.operation == "setup-check":
        from .provisioning import inspect_replies
        from .setup import _read

        if args.path or args.scenario or args.broker or not args.device:
            p.error("supply a model and firmware for offline inspection")
        try:
            raw = _read(args.replies, 4096) if args.replies else None
            if args.replies and raw is None:
                raise ValueError("missing replies")
            result = inspect_replies(args.device, args.firmware, raw)
        except (ValueError, TypeError, RecursionError, OSError):
            p.error("check model, firmware and sanitized reply format")
        print(json.dumps(result, indent=2))
        if not result["pair_supported"] or (
            args.replies and result["stage"] != "connectap_acknowledged"
        ):
            raise SystemExit(1)
        return
    if args.operation == "onboard":
        if not args.device:
            p.error("provide model with --device")
        result = guidance(args.device, args.firmware, args.path or "app")
        if args.scenario == "setup":
            if result["action"] != "lab":
                p.error("setup exercise requires --path spare and a supported model and firmware")
            result["exercise"] = rehearse_setup()
        elif args.scenario and result["model"]:
            result["exercise"] = rehearse(result["model"], args.scenario)
        print(json.dumps(result, indent=2))
        if not result["model"] or not result.get("exercise", {}).get("passed", True):
            raise SystemExit(1)
        return
    if args.path or args.scenario:
        p.error("--path and --scenario require onboard")
    if args.operation == "migration":
        from .migration import preflight

        result = preflight(args.config, args.baseline)
        print(json.dumps(result, indent=2))
        if not result["ready"]:
            raise SystemExit(1)
        return
    if args.operation == "protocol-check":
        from .registration import report
        from .setup import _read, _unique

        try:
            result = report(json.loads(_read(args.health), object_pairs_hook=_unique), time.time())
        except (
            OSError,
            KeyError,
            ValueError,
            TypeError,
            AttributeError,
            OverflowError,
            RecursionError,
        ):
            p.error("provide a fresh, valid collector health file")
        print(json.dumps(result, indent=2))
        if not result["receiving"]:
            raise SystemExit(1)
        return
    if args.operation == "doctor":
        from .doctor import diagnose

        report = diagnose(args.config, args.health, args.state)
        print(json.dumps(report, indent=2))
        if not report["ready"]:
            raise SystemExit(1)
        return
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
    if args.operation == "counter-check":
        from .counter import compare

        try:
            result = compare(sys.stdin)
        except (ValueError, TypeError, OverflowError, RecursionError, ArithmeticError):
            p.error("expected ordered JSON lines with a fixed unit and paired reference")
        print(json.dumps(result, indent=2))
        if result["verdict"] != "consistent_sample":
            raise SystemExit(1)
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
        if args.interval is not None and not 30 <= args.interval <= 86400:
            p.error("choose a simulation interval between 30 and 86400 seconds")
        print(json.dumps(simulate(args.seconds, args.size, args.interval)))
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
        try:
            create(args.directory, args.device, args.firmware, args.topic_model)
        except (ValueError, OSError):
            p.error("check device key, numeric firmware and unused trial directory")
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
        from .doctor import distinct_paths

        if not distinct_paths(args.config, cfg, args.health, args.state):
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
