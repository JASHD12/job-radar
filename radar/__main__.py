"""python3 -m radar scan | kit send <zip or folder> | kit check <zip or folder> | match <kit> <ad.txt>"""
import os, sys, traceback


def quiet(kind, value, trace):
    """The log is public: show the kind of an error and the line of code, never its message."""
    if os.environ.get("RADAR_SHOW") == "1":
        return traceback.print_exception(kind, value, trace)
    from .vault import Locked
    if issubclass(kind, Locked):                                 # messages written by this program, without private data
        return print("stopped:", value)
    print("stopped:", kind.__name__, "at", " < ".join(f"{os.path.basename(f.filename)}:{f.lineno}" for f in reversed(traceback.extract_tb(trace)[-5:])))


def main(args):
    sys.excepthook = quiet
    if args == ["scan"]:
        from . import run
        run.main(os.environ.get("MODE") or "normal")
    elif args[:2] in (["kit", "send"], ["kit", "check"]) and len(args) == 3:
        from . import core, kit
        try:
            if args[1] == "send":
                print(kit.send(args[2]))
            else:
                p = core.profile(core.read_kit(args[2]))
                core.gate(p, None, {})
                print("the kit can be read:", len(p["proof"]), "skills")
        except core.Held as why:
            print("not sent:" if args[1] == "send" else "held:", why)
            sys.exit(1)
    elif args[:1] == ["match"] and len(args) == 3:
        from . import core
        with open(args[2], encoding="utf-8") as f:
            ad = f.read()
        v = core.judge(core.profile(core.read_kit(args[1])), ad.split("\n", 1)[0], ad[:40000], "DE")
        print(v[0], v[1], "|", "; ".join(v[2]) or "-", "| skills:", ", ".join(sorted(v[3])))
    else:
        sys.exit(__doc__)


main(sys.argv[1:])
