# Contributing

Use a short branch from main. Give pull requests a Conventional Commits title
such as `fix: distinguish stale readings from zero`. Explain the behavior, list the
checks you ran and include a synthetic regression case. Squash merge after review.

## Device reports

Choose the [compatibility form](https://github.com/lteawoo/dawon2mqtt/issues/new?template=compatibility.yml)
and describe the exact model, firmware and observation method. Reports based
on documentation or simulated data are welcome. Keep hardware setup, MQTT
reception and control results separate. See [Connecting a plug](docs/en/onboarding.md)
or [초기 연결과 호환성](docs/ko/onboarding.md) before proposing a new profile.
Update both language guides when compatibility changes.

## Local checks

In a fresh Python 3.12 virtual environment run

```sh
python -m pip install -r requirements-ci.txt .
ruff check .
ruff format --check .
python -m unittest discover -s tests -q
git diff --cached --check
```

Keep local IDs, IP addresses, keys, screenshots of real installations and logs out
of contributions. Only run hardware tests on an isolated lab with permission.
Use the private channel in SECURITY.md for suspected vulnerabilities.

To simulate one hour with two devices, run `dawon2mqtt simulate --seconds 3600 --size 2`.
The simulation uses a virtual clock. Run `integration/ha.py` only in a disposable
loopback-only environment. Never point it at an operational Home Assistant instance.

## Releases

On main, CI checks a wheel and a container before Release Please can open a release
pull request. Review the version and changelog before merging. A merged release
PR creates a GitHub release and publishes a versioned image to
`ghcr.io/lteawoo/dawon2mqtt`. No automatic deployment is configured.
Dependencies retain their own licenses. Contributions are under Apache-2.0.
