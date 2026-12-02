"""Builds a read-only static copy of the presentation for hosting.

    uv run python scripts/export_static.py --target dev --out dist/site

The copy contains the page, the recorded timelines, the Genie results, and the access model, with no API and no
actions. It refuses evidence recorded from an uncommitted tree, so every
published figure traces back to a commit. Databricks run links are removed by
default: they expose the workspace address and only open for its users.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from workspace import EVIDENCE, ROOT, git_commit

sys.path.insert(0, str(ROOT / "web"))
from presentation.genie import genie_results  # noqa: E402
from presentation.grants import access_model  # noqa: E402
from presentation.timeline import legacy_timeline, timeline as system_timeline  # noqa: E402

STATIC = ROOT / "web" / "static"
HOSTING_CONFIG = ROOT / "web" / "staticwebapp.config.json"
MARKER = Path("data") / "build.json"


class ExportError(RuntimeError):
    """The static copy cannot be built safely."""


def _prepare(out: Path) -> None:
    if out.exists():
        if any(out.iterdir()) and not (out / MARKER).exists():
            raise ExportError(f"{out} is not an earlier export and is not empty; "
                              "choose another folder")
        shutil.rmtree(out)


def build_site(*, evidence_dir: Path, static_dir: Path, out: Path, commit: str,
               exported_at: str, keep_run_links: bool = False,
               allow_dirty: bool = False) -> dict[str, Any]:
    timeline = legacy_timeline(evidence_dir)
    stops = timeline["stops"]
    if not stops:
        raise ExportError(f"No legacy timeline in {evidence_dir}. "
                          "Run scripts/record_legacy_timeline.py first.")
    platform = system_timeline(evidence_dir, "platform")
    commits = sorted({stop["evidence"]["commit"] for stop in stops + platform["stops"]
                      if stop["evidence"]["commit"]})
    dirty = [c for c in commits if c.endswith("-dirty")]
    if commit.endswith("-dirty") and not allow_dirty:
        raise ExportError(f"The page is built from an uncommitted tree ({commit}). "
                          "Commit the changes first.")
    if dirty and not allow_dirty:
        raise ExportError(f"Evidence was recorded from an uncommitted tree ({', '.join(dirty)}). "
                          "Record it again from a clean commit.")
    if not keep_run_links:
        for stop in stops:
            stop["run_url"] = None

    _prepare(out)
    shutil.copytree(static_dir, out)
    shutil.copyfile(HOSTING_CONFIG, out / "staticwebapp.config.json")
    data = out / "data"
    data.mkdir(exist_ok=True)
    (data / "timeline-legacy.json").write_text(json.dumps(timeline, indent=2) + "\n",
                                               encoding="utf-8")
    if not keep_run_links:
        for stop in platform["stops"]:
            stop["run_url"] = None
    (data / "timeline-platform.json").write_text(json.dumps(platform, indent=2) + "\n",
                                                 encoding="utf-8")
    (data / "genie.json").write_text(json.dumps(genie_results(evidence_dir), indent=2) + "\n",
                                     encoding="utf-8")
    (data / "grants.json").write_text(json.dumps(access_model(), indent=2) + "\n",
                                      encoding="utf-8")
    build = {
        "read_only": True,
        "target": "recorded snapshot",
        "exported_at": exported_at,
        "page_commit": commit,
        "evidence_commits": commits,
        "stops": len(stops),
    }
    (out / MARKER).write_text(json.dumps(build, indent=2) + "\n", encoding="utf-8")
    return build


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", default="dev", help="bundle target whose evidence to use")
    parser.add_argument("--evidence-dir", type=Path,
                        help="evidence folder (default: evidence/<target>)")
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "site")
    parser.add_argument("--keep-run-links", action="store_true",
                        help="keep links to Databricks runs (exposes the workspace address)")
    parser.add_argument("--allow-dirty", action="store_true",
                        help="accept a page or evidence from an uncommitted tree")
    args = parser.parse_args()

    try:
        build = build_site(
            evidence_dir=args.evidence_dir or EVIDENCE / args.target, static_dir=STATIC,
            out=args.out, commit=git_commit(),
            exported_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            keep_run_links=args.keep_run_links, allow_dirty=args.allow_dirty)
    except ExportError as error:
        sys.exit(str(error))
    print(f"Exported {build['stops']} stops to {args.out} "
          f"(page {build['page_commit']}, evidence {', '.join(build['evidence_commits'])})")


if __name__ == "__main__":
    main()
