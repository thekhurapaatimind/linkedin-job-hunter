"""Command line: ``python -m jobhunter <command>``.

    hunt                       LinkedIn job search, evaluate, alert            (data/jobs.db)
    posts [--min-score 70]     hiring-manager posts, evaluate, alert           (data/jobs.db)
    watch [--only A,B]         career pages of the target companies            (data/career_state.json)
    watch --discover [-v]      probe every company's sources; changes nothing
    tracker --setup | --seed   create tracker tabs / load past applications    (data/tracker_seed.json)
"""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from jobhunter.companies.catalog import TARGETS
from jobhunter.config.settings import Settings, get_settings


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="jobhunter", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("hunt", help="LinkedIn job hunt")
    posts = sub.add_parser("posts", help="hiring-manager post hunt")
    posts.add_argument("--min-score", type=int, default=None, help="defaults to MIN_MATCH_SCORE")
    watch = sub.add_parser("watch", help="career-page watcher")
    watch.add_argument("--only", default="", help="comma-separated company names")
    watch.add_argument("--discover", action="store_true", help="probe sources, print results, change nothing")
    watch.add_argument("-v", "--verbose", action="store_true", help="with --discover, list every job")
    tracker = sub.add_parser("tracker", help="career tracker spreadsheet")
    tracker.add_argument("--setup", action="store_true", help="create the tabs and formatting")
    tracker.add_argument("--seed", action="store_true", help="load past applications from the seed file")
    tracker.add_argument("--score-backlog", action="store_true", help="score every row that has no Match Score yet")
    tracker.add_argument("--per-company", type=int, default=60, help="max rows to score per company (default 60)")
    tracker.add_argument("--only", default="", help="comma-separated company names")
    return p


def main(argv: Optional[List[str]] = None, settings: Optional[Settings] = None) -> int:
    args = _parser().parse_args(argv)
    s = settings or get_settings()
    from jobhunter.app import App  # imported late so --help works without optional dependencies

    app = App(s)
    if args.command == "hunt":
        return app.job_hunt().run()
    if args.command == "posts":
        return app.post_hunt(args.min_score if args.min_score is not None else s.min_match_score).run()
    if args.command == "watch":
        pipeline = app.career_watch([c for c in args.only.split(",") if c.strip()])
        if args.discover:
            pipeline.discover(args.verbose)
            return 0
        code = pipeline.run()
        if s.step_summary_path:
            with open(s.step_summary_path, "a", encoding="utf-8") as f:
                f.write("### Career watch\n" + "\n".join(f"- {line}" for line in pipeline.log) + "\n")
        return code
    if args.command == "tracker":
        tracker = app.tracker()
        if not tracker.gateway.book():
            print("No Google credentials or GOOGLE_SHEET_ID; nothing to do.")
            return 1
        if args.score_backlog:
            for line in app.score_backlog(args.per_company, [c for c in args.only.split(",") if c.strip()]):
                print(line)
            return 0
        tracker.setup(TARGETS)
        if args.seed:
            print(f"seeded {tracker.seed(s.tracker_seed_path, TARGETS)} new log rows")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
