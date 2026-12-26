# Order book tests

Three registered tests of order book signals. All failed. These pages hold results only, without the strategy code.

| Question | Data | Main number |
|---|---|---|
| [Can a best-price maker on Hyperliquid earn money if it pulls quotes when Binance moves first?](hyperliquid_maker.md) | Best quotes and trades, 17 days | −1.29 bp per fill after 10 seconds, 0 of 17 days positive |
| [Is book imbalance a better signal without orders younger than 1 second?](order_age.md) | Every single order, 31 days | −0.08 bp against using all orders (t −3.35) |
| [Does waiting for imbalance save money on a $50,000 order?](entry_timing.md) | Every single order, 67 hours, own recording | +0.027 bp, needed 0.30 |
