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
    run = sub.add_parser("run")
    run.add_argument("--once", action="store_true", help="claim at most one message per session")
    run.add_argument("--service-paths", nargs=2, metavar=("STATE", "CONFIG"), help=argparse.SUPPRESS)
    sub.add_parser("status")
    sub.add_parser("doctor", help="check release, local state and board presence without changing them",
                   description="Check the active release, file permissions, CLI markers, board presence, "
                               "provider sign-in and old processes. Sign-in is confirmed by a successful provider "
                               "turn on the current local ACP connection. An unverified check returns nonzero.")
    service_parser = sub.add_parser("service", description="Manage the current user's Legatus service. "
                                    "Set service.env in private host.json for supervisor environment overrides. "
                                    "Windows install prints log-on task XML for manual registration.")
    service_parser.add_argument("action", choices=("install", "uninstall", "status"))
    sub.add_parser("interrupt").add_argument("handle")
    sub.add_parser("stop")
    args = parser.parse_args(argv)
    # Operator reads must precede config.load(), which prepares state for a worker.
    try:
        if args.command == "service":
            from legatuslib.service import manage
            return manage(args.action)
        if args.command == "doctor":
            from legatuslib.health import doctor
            return doctor()
        if args.command == "run" and args.service_paths:
            from legatuslib.service import configure_run
            configure_run(*(config.local_path(p) for p in args.service_paths))
    except (ValueError, KeyError, OSError, LyraError, subprocess.SubprocessError) as exc:
        print(f"legatus: {exc}", file=sys.stderr)
        return 1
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
            from legatuslib.health import print_status
            print_status(configs)
        else:
            if not host.request(root, args.command, handle)["ok"]:
                raise ValueError("no matching active turn or host operation")
        return 0
    except (ValueError, KeyError, OSError, LyraError, subprocess.SubprocessError) as exc:
        print(f"legatus: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
