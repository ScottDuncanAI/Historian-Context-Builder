import argparse
import json

from .export import build
from .query import Catalog, serve
from .validate import audit


def main():
    cli = argparse.ArgumentParser()
    sub = cli.add_subparsers(dest="action", required=True)
    for name in ["build", "validate", "resolve", "serve"]:
        p = sub.add_parser(name)
        p.add_argument("out")
        if name in ("build", "validate"):
            p.add_argument("tags")
            for arg in [
                "evidence",
                "graph",
                "policy",
                "review",
                "previous" if name == "build" else "truth",
            ]:
                p.add_argument("--" + arg)
        elif name == "resolve":
            p.add_argument("text")
            for arg in ("asset", "role", "source", "prop"):
                p.add_argument("--" + arg, default="")
        else:
            p.add_argument("--samples")
    args = vars(cli.parse_args())
    action = args.pop("action")
    if action == "serve":
        return serve(Catalog(**args))
    if action == "resolve":
        result = Catalog(args.pop("out")).resolve_measurement(**args)
    else:
        result = (build if action == "build" else audit)(**args)
    print(json.dumps(result, indent=2))
    if result.get("result") == "FAIL":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
