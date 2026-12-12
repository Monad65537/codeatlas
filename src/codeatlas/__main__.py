import sys

if __name__ == "__main__":
    if not sys.flags.safe_path:
        print("Use the installed codeatlas command or python -P -m codeatlas.", file=sys.stderr)
        raise SystemExit(2)

    from .cli import main

    raise SystemExit(main())
