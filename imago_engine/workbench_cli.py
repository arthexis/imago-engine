"""Local read-only Workbench CLI; no server or provider registration."""
import argparse
import json
from .workbench_inspect import inspect_world, VIEWS


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--world", required=True)
    p.add_argument("--after", type=int, default=0)
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--view", choices=VIEWS, default="summary")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--revision", type=int)
    p.add_argument("--library", help="Existing operator-selected representation library")
    args = p.parse_args()
    print(json.dumps(inspect_world(args.world, after=args.after, limit=args.limit, view=args.view,
                                       offset=args.offset, revision=args.revision, library=args.library),
                     sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
