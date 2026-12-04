"""Move legacy per-handle directories without splitting a CLI root from its guard."""
import json
import os
from pathlib import Path

from . import config
from .connector import store


RESERVED = {"sessions", "roots", "release"}


def is_old_session(path):
    return any((path / name).is_file() for name in ("credentials.json", "acp-session.json", "ledger.json", "status.json", "join.lock"))


def plain_directory(path):
    if path.resolve() != path or not path.is_dir():
        raise ValueError(f"expected a local directory without redirection: {path}")


def legacy_handles(root, configured):
    candidates = set(configured)
    old_roots = root / "roots"
    if os.path.lexists(old_roots):
        plain_directory(old_roots)
        candidates.update(p.name for p in old_roots.iterdir() if os.path.lexists(p / store.LEGATUS_MARKER))
    for path in root.iterdir():
        if not path.name.startswith(".") and path.is_dir() and is_old_session(path):
            candidates.add(path.name)
    candidates.update(h for h in RESERVED if (root / (".legacy-" + h)).exists())
    moves = []
    for h in sorted(candidates):
        store.memory_handle(h)
        old = root / h
        if h in RESERVED and not is_old_session(old):
            staging = root / (".legacy-" + h)
            old = staging if staging.exists() else None
        if (old is not None and os.path.lexists(old)) or os.path.lexists(old_roots / h):
            moves.append((h, old, old_roots / h))
    return moves


def prepare(root, configured, *, migrate):
    sessions = root / "sessions"
    moves = legacy_handles(root, configured)
    if moves:
        if not migrate:
            raise ValueError("legacy state found; run legatus install or run to migrate it")
        from .host import exclusive
        with exclusive(root / "host.lock"):
            # These are valid old handles as well as new layout directory names.
            # Move each whole state aside first. The staging name survives a crash.
            for name in RESERVED:
                path = root / name
                if is_old_session(path):
                    plain_directory(path)
                    config.check_private(path, directory=True)
                    staging = root / (".legacy-" + name)
                    if os.path.lexists(staging):
                        raise ValueError(f"two legacy states for {name}")
                    path.rename(staging)
            old_roots = root / ".legacy-roots"
            if old_roots.is_dir():
                for cli in list(old_roots.iterdir()):
                    if os.path.lexists(cli / store.LEGATUS_MARKER):
                        target = config.private_directory(root / "roots") / store.memory_handle(cli.name)
                        if os.path.lexists(target):
                            raise ValueError(f"two legacy CLI roots for {cli.name}")
                        cli.rename(target)
            config.private_directory(sessions)
            moves = legacy_handles(root, configured)
            for h, old, cli in moves:
                dest = sessions / h
                if dest.exists():
                    plain_directory(dest)
                if old is not None and os.path.lexists(old):
                    plain_directory(old)
                    config.check_private(old, directory=True)
                    if os.path.lexists(dest):
                        raise ValueError(f"both old and new state exist for {h}")
                if os.path.lexists(cli):
                    plain_directory(cli)
                    marker = cli / store.LEGATUS_MARKER
                    config.check_private(marker)
                    if (store.read_json(marker) or {}).get("handle") != h:
                        raise ValueError(f"CLI marker does not match {h}")
                    if os.path.lexists(dest / "cli") or (old is not None and os.path.lexists(old / "cli")):
                        raise ValueError(f"two CLI roots for {h}")
            for h, old, cli in moves:
                dest = sessions / h
                if old is not None and old.exists():
                    # Rewrite only known absolute runner-file locations. Doing
                    # this before the rename makes an interrupted move retryable.
                    ledger = old / "model_control.json"
                    if ledger.exists():
                        config.check_private(ledger)
                        records = json.loads(ledger.read_text(encoding="utf-8"))
                        changed = False
                        for record in records.values():
                            for field in ("result_path", "confirm_path", "hook_pid_path"):
                                value = record.get(field)
                                original = root / h
                                if isinstance(value, str) and Path(value).is_relative_to(original):
                                    record[field] = str(dest / Path(value).relative_to(original))
                                    changed = True
                        if changed:
                            store.write_json(ledger, records)
                    old.rename(dest)
                if cli.exists():
                    config.private_directory(dest)
                    cli.rename(dest / "cli")  # includes marker and CLI credentials
    else:
        config.private_directory(sessions)
