"""Legatus phase 1 host. Run with --help for the local operator commands."""
import argparse
import asyncio
import subprocess
import sys

from legatuslib import config, host, session
from legatuslib import manage as roster_commands
from legatuslib.connector import LyraError, store


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    roster_commands.parsers(sub)
    join = sub.add_parser("join")
    join.add_argument("handle")
    join.add_argument("--invite", choices=["-"], required=True, help="read the one-time invite from stdin")
    adopt = sub.add_parser("adopt")
    adopt.add_argument("handle")
    adopt.add_argument("--from", dest="source", required=True, help="existing lyra-link state directory")
    adopt.add_argument("--ca-bundle", help="CA bundle for the existing Lyra server")
    sub.add_parser("run").add_argument("--once", action="store_true", help="claim at most one message per session")
    sub.add_parser("status")
    sub.add_parser("interrupt").add_argument("handle")
    sub.add_parser("stop")
    args = parser.parse_args(argv)
    try:
        if args.command in roster_commands.COMMANDS:
            return roster_commands.run(args)
        if args.command in ("adopt", "join"):
            return roster_commands.enroll(args, session.join)
        if args.command in ("interrupt", "stop"):
            # The running host can still own a worker removed from host.json.
            root = config.state_dir()
            config.check_private(root, directory=True)
            handle = store.memory_handle(args.handle) if args.command == "interrupt" else None
        elif args.command == "status" and not config.config_path().exists():
            root, configs = config.state_dir(), {}
        else:
            root, configs = config.load(migrate=args.command == "run", allow_empty=args.command == "status")
        if args.command == "run":
            return 0 if asyncio.run(host.run(root, configs, args.once, globals().get("_legatus_selection"))) else 1
        elif args.command == "status":
            print("HANDLE\tPRINCIPAL_ID\tPHASE\tMESSAGE\tMODEL\tLAST ERROR\tSTOP REASON\tEFFORT")
            for h in configs:
                data = store.read_json(store.hdir(h) / "status.json") or {}
                credentials = store.creds_path(h)
                principal_id = "-"
                if credentials.exists():
                    config.check_private(credentials)
                    principal_id = (store.read_json(credentials) or {}).get("principal_id") or "-"
                print("\t".join([h, str(principal_id), data.get("phase", "offline")] + [
                    str(data.get(k) or "-") for k in ("message_id", "model", "last_error", "stop_reason", "effort")]))
        else:
            if not host.request(root, args.command, handle)["ok"]:
                raise ValueError("no matching active turn or host operation")
        return 0
    except (ValueError, KeyError, OSError, LyraError, subprocess.SubprocessError) as exc:
        print(f"legatus: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
