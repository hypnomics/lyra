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
    staged_roots = root / ".legacy-roots"
    for parent in (old_roots, staged_roots):
        if os.path.lexists(parent):
            plain_directory(parent)
            candidates.update(p.name for p in parent.iterdir() if os.path.lexists(p / store.LEGATUS_MARKER))
    for path in root.iterdir():
        if not path.name.startswith(".") and path.is_dir() and is_old_session(path):
            candidates.add(path.name)
    candidates.update(h for h in RESERVED if os.path.lexists(root / (".legacy-" + h)))
    moves = {}
    for h in sorted(candidates):
        store.memory_handle(h)
        old = root / h
        if h in RESERVED:
            staging = root / (".legacy-" + h)
            if not is_old_session(old):
                old = staging
            elif os.path.lexists(staging):
                raise ValueError(f"two legacy states for {h}")
        cli = old_roots / h
        staged_cli = staged_roots / h
        if os.path.lexists(staged_cli / store.LEGATUS_MARKER):
            if os.path.lexists(cli):
                raise ValueError(f"two legacy CLI roots for {h}")
            cli = staged_cli
        old = old if os.path.lexists(old) else None
        cli = cli if os.path.lexists(cli) else None
        if old is not None or cli is not None:
            moves[h] = (old, cli)
    return moves


def check(root, configured):
    """Return each pending handle's (state source, CLI source). Raise on conflicting copies."""
    sessions = root / "sessions"
    moves = legacy_handles(root, configured)
    # A legacy handle named 'sessions' moves aside with all its contents.
    # Only an actual destination namespace can contain a conflicting copy.
    has_destinations = os.path.lexists(sessions) and not is_old_session(sessions)
    if has_destinations:
        plain_directory(sessions)
        config.check_private(sessions, directory=True)
    for h, (old, cli) in moves.items():
        dest = sessions / h
        if has_destinations and os.path.lexists(dest):
            plain_directory(dest)
            if old is not None:
                raise ValueError(f"both old and new state exist for {h}")
        if old is not None:
            plain_directory(old)
            config.check_private(old, directory=True)
        if cli is not None:
            plain_directory(cli)
            marker = cli / store.LEGATUS_MARKER
            config.check_private(marker)
            if (store.read_json(marker) or {}).get("handle") != h:
                raise ValueError(f"CLI marker does not match {h}")
            if ((has_destinations and os.path.lexists(dest / "cli"))
                    or (old is not None and os.path.lexists(old / "cli"))):
                raise ValueError(f"two CLI roots for {h}")
    return moves


def prepare(root, configured, *, migrate):
    moves = check(root, configured)
    sessions = root / "sessions"
    if moves:
        if not migrate:
            raise ValueError("legacy state found; run legatus install or run to migrate it")
        from .host import exclusive
        with exclusive(root / "host.lock"):
            check(root, configured)
            # These are valid old handles as well as new layout directory names.
            # Move each whole state aside first. The staging name survives a crash.
            for name in RESERVED:
                path = root / name
                if is_old_session(path):
                    staging = root / (".legacy-" + name)
                    path.rename(staging)
            old_roots = root / ".legacy-roots"
            if old_roots.is_dir():
                for cli in list(old_roots.iterdir()):
                    if os.path.lexists(cli / store.LEGATUS_MARKER):
                        target = config.private_directory(root / "roots") / store.memory_handle(cli.name)
                        cli.rename(target)
            config.private_directory(sessions)
            moves = legacy_handles(root, configured)
            for h, (old, cli) in moves.items():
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
                if cli is not None:
                    config.private_directory(dest)
                    cli.rename(dest / "cli")  # includes marker and CLI credentials
    else:
        config.private_directory(sessions)
