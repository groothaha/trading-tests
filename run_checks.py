"""Run the shared checks on every saved return series and rewrite each report.

The number of tries and the overlap in days come from the research records and were
fixed before the shared checks were run. Overnight Nasdaq has its own script, because
its returns are rebuilt from Yahoo prices.
"""
from pathlib import Path

from backtest_checks import Config, check, write

ROOT = Path(__file__).parent / "strategies"
RUNS = [  # folder, returns, name, tries, comparison, settings
    ("shadow_execution", "saving_vs_aggressive", "Shadow orders vs aggressive orders", 2, None, {}),
    ("shadow_execution", "saving_vs_random", "Shadow orders vs random timing", 2, None, {}),
    ("deribit_mm", "all_fills", "Deribit options, every fill", 2, None, {"how": "sum"}),
    ("deribit_mm", "kept_fills", "Deribit options, fills the model kept", 2, None, {"how": "sum"}),
    ("token_unlocks", "edited_schedule", "Token unlocks, schedule edited later", 9, None, {"lags": 8}),
    ("token_unlocks", "point_in_time", "Token unlocks, schedule known at the time", 9, "basket", {"lags": 8}),
    ("limit_up_short", "returns", "Limit-up short, backtest", 14, None, {}),
    ("limit_up_short", "forward_returns", "Limit-up short, paper forward test", 1, None, {}),
    ("option_straddles", "returns", "Option straddles at bid and ask", 6, None, {}),
]


def run(folder, file, name, trials, placebo, settings):
    results = ROOT / folder / "results"
    source = results / f"{file}.csv"
    r = check(source, trials, placebo=placebo and results / f"{placebo}.csv", config=Config(**settings))
    write(r, results / file, name, source)
    return r


if __name__ == "__main__":
    for job in RUNS:
        r = run(*job)
        print(f"{job[2]:45} {r['verdict']:18} {r['sample']['days']:5} days  failed: {', '.join(r['failed']) or '-'}")
