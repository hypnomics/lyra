"""Legatus phase 1 host. Run with --help for the local operator commands."""
import argparse
import asyncio
import subprocess
import sys

from legatuslib import config, host, identity, session
from legatuslib.connector import LyraError, store


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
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
        root, configs = config.load()
        handle = getattr(args, "handle", None)
        if handle and handle not in configs:
            raise ValueError("unknown session handle")
        if args.command == "adopt":
            with host.exclusive(store.hdir(handle) / "join.lock"):
                principal_id = identity.adopt(configs[handle], args.source, args.ca_bundle)
                print(f"Adopted {handle} (principal_id={principal_id})")
        elif args.command == "join":
            with host.exclusive(store.hdir(handle) / "join.lock"):
                principal_id = session.join(configs[handle], sys.stdin.readline().strip())
                print(f"Joined {handle} (principal_id={principal_id})")
        elif args.command == "run":
            return 0 if asyncio.run(host.run(root, configs, args.once)) else 1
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
