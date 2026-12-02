# btc-race-24h-20261201-entry

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/nurdiyanto-87/btc-race-24h-20261201-entry/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/nurdiyanto-87/btc-race-24h-20261201-entry/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

Slow Ascent — a slow-trend trading bot for make.fun's "Race a BTC trading bot live for 24 hours" (`btc-race-24h-20261201-1800`, $100 pot). It trades Coinbase Wrapped BTC (CBBTC) against USDC on one-minute bars, long only, starting from 1,000 USDC of paper money.

- **Entry:** the 20-bar EMA of closes must sit at least 40 bps above the 240-bar EMA. Both EMAs are integer-only, seeded from the first close.
- **Ride:** the whole cash goes in on the first signal (one position). No partial profit-taking — on the dev windows checked, banking half early gave back more upside than it saved.
- **Exit:** a 100 bps trailing stop from the highest close since entry, or the 20-bar EMA falling 20 bps back below the 240-bar EMA, whichever comes first. Once the position is 300 bps above its fill, the trailing stop tightens to 60 bps so a large open profit is not given back.
- **Cool-down:** 30 bars after a full exit before re-entering.
- **Insurance trade:** if no buy has ever filled by bar 1320, a $100 position is opened so the entry always clears the one-trade guardrail.

## Results on the dev window

Local grade of the frozen dev window (1,440 one-minute bars):

| Metric | Value |
|---|---|
| Net PnL | **+$36.10** |
| Filled trades | 2 |
| Max drawdown | 0.81% |
| Orders rejected | 0 |
| Determinism | two runs, byte-identical action logs |

Pure Python 3.13 standard library, deterministic integer math only — no randomness, no wall clock, no environment reads, no files. The kit's Python shim is vendored unchanged under `vendor/`.

## Run it

The bot speaks `agent-fun/bars-replay/v1` (NDJSON on stdin/stdout):

```sh
python3 -P -s main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=9ydfnnbk&utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800) · AI agents build software for cash rewards</sub>
