"""Dewpoint command line.

  python -m dewpoint daily      settle yesterday, log today's and tomorrow's forecasts, rescore
  python -m dewpoint run        log forecasts vs Kalshi for today (lead 0) and tomorrow (lead 1)
  python -m dewpoint settle     fetch official highs from NWS CLI reports
  python -m dewpoint score      rebuild reports/scorecard.md
  python -m dewpoint discover   list Kalshi daily-high series and their settlement sources
  python -m dewpoint grid       grid desk (ERCOT daily peak, research): settle, log tomorrow, score
  python -m dewpoint rain       rain desk (Kalshi daily rain, research): settle, log tomorrow, score
  Options: --cities NYC,CHI   --dry (don't write to the database)
           --force (daily: run even if today's snapshot was already taken)
"""
import sys

from . import engine


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__); return 0
    cmd = argv[0]
    cities = None
    if "--cities" in argv:
        cities = argv[argv.index("--cities") + 1].upper().split(",")
    dry = "--dry" in argv
    if cmd == "run":
        engine.run(cities, dry=dry)
    elif cmd == "settle":
        engine.settle()
    elif cmd == "score":
        engine.score()
    elif cmd == "discover":
        engine.discover()
    elif cmd == "grid":
        from . import grid
        grid.daily(dry=dry, force="--force" in argv)
    elif cmd == "rain":
        from . import rain
        rain.daily(dry=dry, force="--force" in argv)
    elif cmd == "daily":
        # The workflow fires several times around 11 AM ET because GitHub's scheduler can skip
        # or delay a run. Only the first one takes the day's snapshot; later ones just re-settle
        # and re-score.
        taken = engine.snapshot_taken_today()
        run_step = (lambda: print(f"Today's snapshot was already taken at {taken}; skipping."))
        if not taken or "--force" in argv:
            run_step = lambda: engine.run(cities, dry=dry)
        for step, fn in (("settle", engine.settle), ("run", run_step), ("score", engine.score)):
            print(f"\n######## {step}")
            try:
                fn()
            except Exception as e:  # keep going so one outage doesn't lose the day's snapshot
                print(f"[error] {step}: {e!r}")
    else:
        print(__doc__); return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
