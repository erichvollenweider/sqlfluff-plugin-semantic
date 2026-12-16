"""Shared pytest configuration.

``--show-results N`` prints, after the run, up to N tests with their result:
failures first, then errors, skipped tests and passed ones. ``all`` shows every
test (the default of ``make``) and 0 hides the list.
"""

# Order in which the results are shown, and their color.
_OUTCOMES = (("failed", "red"), ("error", "red"), ("skipped", "yellow"), ("passed", "green"))


def _show_limit(value):
    """Parse --show-results: a number of tests, or 'all' (no limit)."""
    if value == "all":
        return None
    limit = int(value)
    if limit < 0:
        raise ValueError(value)
    return limit


def pytest_addoption(parser):
    parser.addoption(
        "--show-results",
        type=_show_limit,
        default=0,
        metavar="N|all",
        help="after the run, show up to N test results (or all), failures first",
    )


def pytest_terminal_summary(terminalreporter, config):
    limit = config.getoption("--show-results")
    if limit == 0:
        return

    results = []
    seen = set()
    for outcome, color in _OUTCOMES:
        for report in terminalreporter.stats.get(outcome, []):
            # A test that fails in teardown also has a passed report: keep the worst.
            if report.nodeid not in seen:
                seen.add(report.nodeid)
                results.append((outcome, color, report.nodeid))
    if not results:
        return

    shown = results[:limit]
    terminalreporter.section(f"results ({len(shown)} of {len(results)})")
    for outcome, color, nodeid in shown:
        terminalreporter.write(f"{outcome.upper():<8}", **{color: True, "bold": True})
        terminalreporter.write_line(f" {nodeid}")
