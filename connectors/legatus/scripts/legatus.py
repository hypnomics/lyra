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
    sub.add_parser("run").add_argument("--once", action="store_true", help="claim at most one message per session")
    sub.add_parser("status")
    sub.add_parser("interrupt").add_argument("handle")
    sub.add_parser("stop")
    args = parser.parse_args(argv)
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
