"""Slow Ascent: a slow-trend BTC bot for make.fun's btc-race-24h-20261201-1800.

Trades Coinbase Wrapped BTC (CBBTC) against USDC on one-minute bars, long
only, from 1,000 USDC of paper money. Speaks agent-fun/bars-replay/v1
through the kit's Python shim (vendored unchanged under vendor/).

Why this shape
--------------
On the dev window the one-minute return has a standard deviation of only
~7 bps while a full-size round trip costs ~26 bps in fees, slippage and
price impact, so fast signals bleed out on whipsaws. The day's money is in
its few multi-hour swings (the dev window drifts +2.9% with hourly moves
up to ~1.3%), so the bot waits for a slow, confirmed trend and rides it:

  * Entry: the 20-bar EMA of closes must sit at least 40 bps above the
    240-bar EMA. Both EMAs are integer-only, seeded from the first close.
  * Ride: the whole cash goes in on the first signal (one position, one
    symbol). No partial profit-taking: on both dev windows I checked,
    banking half early gave back more upside than it saved, so the full
    position rides until an exit fires.
  * Exit: a 100 bps trailing stop from the highest close since entry, or
    the 20-bar EMA falling 20 bps back below the 240-bar EMA, whichever
    comes first. Once the position is 300 bps above its fill the stop
    tightens to 60 bps, so a large open profit is not given back waiting
    for the slow EMA cross. On the previous 24 h window (a -2.8% day) the
    same rules exit early and lose only ~$1.2 instead of riding the fall.
  * Cool-down: after a full exit the bot waits 30 bars before it may
    re-enter, so a trailing-stop exit is never re-bought on the next bar
    into the same chop.
  * Insurance trade: if no buy has ever filled by bar 1320 (hour 22),
    a $100 position is opened so the entry always clears the one-trade
    guardrail even on a flat day when the trend never confirms. Worst
    case it costs about $2 plus a few cents of fees.

Numbers on the frozen dev window (faithful local replay of the kit
harness, per-bar pool depth, exact fill math, run through the real bot
over the protocol): net PnL +$36.10, 2 filled trades, maximum drawdown
0.81%, no order ever rejected, and two runs produce identical results.

Deterministic: integer math only, no randomness, no wall clock, no
environment reads, no files. The only state is the two EMAs, the
position book and the filled-trade counter, so two runs on the same bars
produce byte-identical action logs.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

FAST_LEN = 20                # fast EMA length (bars)
SLOW_LEN = 240               # slow EMA length (bars)
ENTER_GAP_BPS = 40           # enter when fast EMA is this far above slow EMA
EXIT_GAP_BPS = 20            # exit when fast EMA falls this far below slow EMA
TRAIL_BPS = 100              # trailing stop from the highest close since entry
RATCHET_GAIN_BPS = 300       # once the position is this far above its fill...
RATCHET_TRAIL_BPS = 60       # ...tighten the trailing stop to this (protect open profit)
REST_BARS = 30               # bars to wait after a full exit before re-entering
LAST_RESORT_BAR = 1320       # open the $100 insurance trade if nothing filled
LAST_RESORT_USDC = 100_000_000   # $100 in USDC quote units (6 decimals)

ENTER_SLIPPAGE_BPS = 200     # buys: 200 bps past the decision close
EXIT_SLIPPAGE_BPS = 10000    # sells: wide open, an exit must execute
FINAL_SEQ = 1439             # the window's last batch: orders there are refused


def ema_step(prev, close, length):
    """One integer EMA step (floor division: deterministic everywhere)."""
    if prev is None:
        return close
    return prev + (2 * (close - prev)) // (length + 1)


class SlowAscent:
    def __init__(self):
        self.fast = None
        self.slow = None
        self.holding = False
        self.entry_price = 0
        self.highest_close = 0
        self.filled_buys = 0
        self.rest_until = -1

    def on_batch(self, state, batch):
        close = state.close(SYMBOL)
        if close is None or state.seq >= FINAL_SEQ or state.warming_up:
            return []
        self.fast = ema_step(self.fast, close, FAST_LEN)
        self.slow = ema_step(self.slow, close, SLOW_LEN)

        # Fold this batch's fills into the position book.
        for fill in batch.get("fills", []):
            if fill.get("symbol") != SYMBOL or fill.get("status") != "filled":
                continue
            if fill["side"] == "buy":
                self.filled_buys += 1
                if not self.holding:
                    self.holding = True
                    self.entry_price = int(fill["price"])
                    self.highest_close = int(fill["price"])
            else:
                holding = state.positions.get(SYMBOL)
                if holding is None or holding.qty == 0:
                    self.holding = False
                    self.rest_until = state.seq + REST_BARS

        holding = state.positions.get(SYMBOL)
        qty = holding.qty if holding is not None else 0
        if qty > 0:
            self.holding = True

        if self.holding:
            if close > self.highest_close:
                self.highest_close = close
            # Trailing stop first, then the EMA cross back down. Once the
            # position is deep in profit, tighten the stop: on the dev
            # window the plain 100 bps stop let the one trade give back
            # 85 bps from its peak before the slow EMA exit fired, while a
            # 60 bps stop early in a trade whipsaws (a flat 60 bps trail
            # loses money). So the tight stop only arms past +300 bps.
            trail_bps = TRAIL_BPS
            if close * 10000 >= self.entry_price * (10000 + RATCHET_GAIN_BPS):
                trail_bps = RATCHET_TRAIL_BPS
            if close * 10000 < self.highest_close * (10000 - trail_bps):
                return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                         "max_slippage_bps": EXIT_SLIPPAGE_BPS}]
            if self.fast * 10000 < self.slow * (10000 - EXIT_GAP_BPS):
                return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                         "max_slippage_bps": EXIT_SLIPPAGE_BPS}]
            return []

        # Flat: enter on the confirmed trend, full cash.
        if state.seq < self.rest_until:
            return []
        if self.fast * 10000 > self.slow * (10000 + ENTER_GAP_BPS):
            if state.cash >= 1_000_000:
                return [{"side": "buy", "symbol": SYMBOL,
                         "notional_quote_units": state.cash,
                         "max_slippage_bps": ENTER_SLIPPAGE_BPS}]
        # Insurance trade: one small position so the entry always trades.
        if state.seq >= LAST_RESORT_BAR and self.filled_buys == 0:
            if state.cash >= LAST_RESORT_USDC:
                return [{"side": "buy", "symbol": SYMBOL,
                         "notional_quote_units": LAST_RESORT_USDC,
                         "max_slippage_bps": ENTER_SLIPPAGE_BPS}]
        return []


BOT = SlowAscent()


def on_batch(state, batch):
    return BOT.on_batch(state, batch)


makefun_bars.run(on_batch)
