"""Local read-only Workbench CLI; no server or provider registration."""
import argparse
import json
from .workbench_inspect import inspect_world


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--world", required=True)
    p.add_argument("--after", type=int, default=0)
    p.add_argument("--limit", type=int, default=50)
    args = p.parse_args()
    print(json.dumps(inspect_world(args.world, after=args.after, limit=args.limit),
                     sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
