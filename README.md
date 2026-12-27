# HookInvariant

Validate idempotency and state transitions from webhook processing evidence.

**Status** Local proof of concept. See the [roadmap](ROADMAP.md) for product acceptance criteria and release status.

## Overview

Event-driven application teams need to prove that duplicate deliveries do not repeat side effects and invalid transitions do not mutate state.

## Quickstart

Requires Python 3.11 or later. Use a system Python installation. The checker reads local files. The optional receiver demo uses Python’s standard-library `sqlite3` module and a temporary database.


```sh
git clone https://github.com/Parsa-Emami/hook-invariant.git
cd hook-invariant
python3 check.py examples/pass.json
python3 check.py examples/finding.json
python3 receiver.py
python3 -m unittest discover -s tests -v
```

The finding fixture deliberately exits with status 1 and reports `duplicate_applied`.

## Local receiver

Run `python3 receiver.py` for a single synthetic order. The receiver records nine attempts, one payment and one shipment. Four threads retry the same shipment using separate SQLite connections. The JSON report contains the actual delivery order and the committed business effects. No network service or credentials are involved. See the [demo contract](docs/cli.md#receiver-demo) for expected results and limits.

- [CLI contract and examples](docs/cli.md)
- [Architecture](docs/architecture.md) and [threat model](docs/threat-model.md)
- [Project rules](RULES.md), [roadmap](ROADMAP.md), and [contributing](CONTRIBUTING.md)
- [Security reporting](SECURITY.md) and [license](LICENSE)
- [Published documentation](https://parsa-emami.github.io/hook-invariant/)
