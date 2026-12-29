"""Model-specific setup decisions and offline, reply-only inspection."""

import json
import re

from .protocol import VERSION, _unique_keys, model_code

# Provisioning and runtime capabilities are separate. Never choose a writer
# from a firmware number, MQTT topic family or the spelling of an ACK.
_ROUTES = {
    ("B540_W", "1.01.24"): "direct_mqtt",
    ("B530_W", "2.01.58"): "unverified",
}
_ADDRESS = re.compile(r"(?:[0-9a-fA-F]{12}|(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2})")


def setup_profile(model, firmware):
    code = model_code(model)
    if isinstance(firmware, str):
        firmware = firmware[1:] if firmware.startswith(("V", "v")) else firmware
    version = firmware if isinstance(firmware, str) and VERSION.fullmatch(firmware) else None
    route = _ROUTES.get((code, version), "unknown")
    return {
        "model": code,
        "firmware": version,
        "method": route,
        "pair_supported": route == "direct_mqtt",
    }


def address(value):
    if not isinstance(value, str) or not _ADDRESS.fullmatch(value):
        raise ValueError("invalid setup address")
    return value.replace(":", "").lower()


def acknowledgement(obj, expected):
    """Accept either known spelling, rejecting contradictory or duplicate ACKs."""
    if not isinstance(obj, dict) or ("response" in obj) == ("respone" in obj):
        raise ValueError("ambiguous acknowledgement")
    if address(obj.get("mac")) != expected:
        return "identity_changed"
    result = obj.get("response", obj.get("respone"))
    if not isinstance(result, str) or not result:
        raise ValueError("missing acknowledgement")
    return "acknowledged" if result == "OK" else "not_acknowledged"


def inspect_replies(model, firmware, raw):
    """Inspect a local, sanitized transcript for the known setup handshake.

    Only evaluate responses in order. This cannot verify the model, the
    requests that preceded them, the Wi-Fi link or MQTT connectivity.
    """
    result = setup_profile(model, firmware)
    if not result["model"] or not result["firmware"]:
        raise ValueError("exact model and firmware required")
    result.update(offline=True, sent_settings=False, mqtt_verified=False)
    if raw is None:
        result["stage"] = "no_replies"
        return result
    if len(raw) > 4096:
        raise ValueError("oversized transcript")
    lines = raw.decode("ascii").splitlines()
    if not 1 <= len(lines) <= 3:
        raise ValueError("expected one to three reply lines")
    match = re.fullmatch(r"START_OK:([a-fA-F0-9:]+)#", lines[0])
    if not match:
        raise ValueError("unrecognized greeting")
    expected = address(match[1])
    result["stage"] = "greeting_only"
    for stage, line in zip(("settings", "connectap"), lines[1:], strict=False):
        obj = json.loads(line, object_pairs_hook=_unique_keys)
        if not isinstance(obj, dict) or set(obj) - {"response", "respone", "mac"}:
            raise ValueError("only sanitized responses are allowed")
        status = acknowledgement(obj, expected)
        result["stage"] = f"{stage}_{status}"
        if status != "acknowledged":
            break
    return result
