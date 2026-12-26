# Trading tests

Six trading ideas I tested, with the code and the reasons they did or did not hold up. Every return series goes through one separate tool, [backtest-checks](https://github.com/groothaha/backtest-checks), pinned to one version.

None of them is a strategy I would call ready to trade. The point is how each result was checked.

| Strategy | Original verdict | Shared checks | Could it be traded? |
|---|---|---|---|
| [Deribit option market making](strategies/deribit_mm) | Rejected | Not judged: 12 days | No. A model that spots bad fills cut the loss but fees still exceeded the edge |
| [Shadow execution](strategies/shadow_execution) | Half passed | Not judged: 17 days | Resting orders saved 1.35 bp against aggressive ones. Copying other orders added nothing |
| [Token unlock short](strategies/token_unlocks) | Failed | Fail | No. Most of the profit was gone once I used schedules as they were visible at the time |
| [Limit-up short, Korea](strategies/limit_up_short) | Passed | Pass | Mostly not. One broker's lending list covered 9% of the trades |
| [Option straddles](strategies/option_straddles) | Rejected | Fail | No. Good at the middle price, large loss at real quotes |
| [Overnight Nasdaq](strategies/overnight_nasdaq) | None for this version | Fail | Depends on costs. Fails at 2 bp per night, passes at 1 bp |

The original verdict stays the official one. The shared checks came later and are shown next to it. They need at least 30 days, and I did not lower that to get an answer for the two short tests.

Three more tests of [order book signals](order_book_tests) are included as results only. All three failed.

## What the shared checks cannot see

They only read returns. Two cases here show the limit:

- The unlock test **passes** with a schedule that was edited later. The tool cannot tell that the dates were not known at the time.
- The limit-up short **passes** although most of the shares could probably not be borrowed.

So every page also says where the data came from and whether the trade could be made.

## Layout

- `strategies/NAME/strategy.py`: short, readable code.
- `strategies/NAME/original/`: the code that produced the registered result, unchanged, for the three tests where it was hashed first. Comments are partly in Korean. SHA-256 values are in [HASHES.txt](HASHES.txt).
- `strategies/NAME/results/`: returns, and the report of the shared checks.

I wrote the short versions afterwards and compared them with the original output: every trade matches, up to rounding.

## Run

```bash
pip install -r requirements.txt
python run_checks.py        # shared checks on the saved returns
python -m pytest            # hand-calculated examples for each strategy
python strategies/overnight_nasdaq/strategy.py
```

Raw market data is not included, so the other strategy scripts need the data named on their pages. The hashes show that a file has not changed since it was hashed. They do not prove when it was written.

These six are a selection from a larger number of tests, most of which failed. AI tools were used to write code and draft text.
