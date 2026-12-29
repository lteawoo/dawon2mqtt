"""Generate an independent, password-protected receiver for one device."""

import json
from pathlib import Path

from .protocol import Device


def create(directory, key, firmware=None, topic_model=None):
    d = Device("plug", "Plug", key, ttl=600, expected_firmware=firmware, topic_model=topic_model)
    root = Path(directory)
    root.mkdir(mode=0o700, exist_ok=False)

    def write(name, value):
        path = root / name
        path.touch(mode=0o600, exist_ok=False)
        path.write_text(value, encoding="utf-8")

    write(
        "broker.conf",
        """listener 1883
allow_anonymous false
password_file /run/d2m/users
acl_file /run/d2m/acl
persistence false
connection_messages false
log_type error
""",
    )
    write(
        "acl",
        f"""user {d.topic_key}
topic write {d.rx}#
topic read {d.tx}
topic read {d.tx}/#

user receiver
topic read {d.rx}#

user reporter
topic write dawon2mqtt/trial/#
topic write homeassistant/+/dawon2mqtt_trial_plug/+/config
topic read homeassistant/status

user observer
topic read dawon2mqtt/trial/#
topic read homeassistant/+/dawon2mqtt_trial_plug/+/config
""",
    )

    def broker(user):
        return {
            "host": "meter-broker",
            "port": 1883,
            "username": user,
            "password_file": "/run/clients/" + user + ".txt",
            "allow_lan_plaintext": True,
        }

    config = {
        "instance": "trial",
        "source": broker("receiver"),
        "destination": broker("reporter"),
        "devices": [{"alias": d.alias, "name": d.name, "key": key, "ttl": 600}],
    }
    if firmware:
        config["devices"][0]["expected_firmware"] = firmware
    if topic_model:
        config["devices"][0]["topic_model"] = topic_model
    write("config.json", json.dumps(config, indent=2))
    write("device", d.topic_key + "\n")
