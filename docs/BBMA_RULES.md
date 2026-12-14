# BBMA rule specification (as implemented) and open ambiguities

**Status: ASSUMPTIONS, NOT OFFICIAL RULES.** BBMA ("Oma Ally" style) is a community methodology with no
canonical specification. The rules below are the most common reading I know of, written down precisely so they can be
tested. They were **not** verified against Oma Ally's own material in this session (no source access). Every value is
configurable in `config/default.toml` / `BBMAConfig`. If your teacher's rules differ, change the rule, then re-run the
comparison - a different variant is a different strategy.

All rules evaluate **closed candles only**. Indicator value at bar *i* uses bars <= *i*. BUY rules are the exact
price-mirror of SELL rules (verified by test), so only SELL is written out.

## Indicators (defaults)
| Item | Default | Configurable | Note |
|---|---|---|---|
| Bollinger Bands | SMA(close,20), 2.0 population std | period, dev | MT5 uses population std |
| MA5 High / Low | LWMA(5) of High / Low | period, type (sma/ema/lwma/smma) | variants use SMA/EMA/LWMA - **ambiguity #1** |
| MA10 High / Low | LWMA(10) of High / Low | same | |
| MA50 | EMA(50) of Close | same | |
| ATR | Wilder 14 | period | used only for tolerances / stops |
| Mid-BB slope | mid - mid[5 bars ago] | bars | used for HTF bias |

## Setups (SELL; BUY mirrored)
Let `up`/`mid` = BB upper/middle, `tol = touch_tol_atr * ATR` (0.15).

1. **EXTREME** - `MA5High > up` (optionally also `MA10High > up`). Event fires on the first bar (rising edge).
   *Meaning*: stretched, reversal *candidate*. Not an entry by default (`entry_setups`).
   *Invalid when*: price keeps closing above `up` and MA5High keeps expanding (no rejection) - handled by MHV/SL.
   *Expires*: context only; downstream setups look back `mhv_window` (10) / `reentry_window` (30) bars.
2. **MHV** (spec says "Momentum High Volume"; in Indonesian BBMA material I recall it as "Market Hilang Volume" -
   **ambiguity #2, please confirm**). Implemented as price-action *failure to re-extreme*: within `mhv_window` bars after
   an Extreme, with `MA5High <= up` again, a bearish candle with `High >= up - tol`, `Close < up`, and `High <= highest
   high of the previous mhv_window bars`. Volume is **not** used (tick volume is unreliable for CFD gold).
   *Invalid/expired*: after `mhv_window` bars, or a new Extreme resets the chain.
3. **REENTRY** - after an Extreme/MHV origin within `reentry_window` bars **and** a close below mid-BB since the origin,
   price re-tests mid-BB from below: `High >= mid - tol`, `Close < mid`, bearish candle. Rising edge only.
   **Ambiguity #3**: some teachers call "re-entry" the retest of MA5/10 or the Extreme band itself; others the first
   pullback to mid-BB after a reversal. Only the mid-BB retest is implemented.
4. **MOMENTUM** - first close through mid-BB (`Close<mid`, `prevClose>=prevMid`), below MA5Low and MA10Low, body >=
   `momentum_body_atr` * ATR (0.5). Off by default as an entry.
5. **CSAK** (spec: "Candle Stop Alert"; community usage I recall is different/unclear - **ambiguity #4**). Implemented
   only as an *event column* (`Close > up`) and an optional veto (`csak_veto`, **off**). Not used for entries.
6. **Zero Loss** - a *trade-management* concept (move stop to entry after a favourable confirmation), not an entry rule.
   **Not implemented** (a documented, deliberate omission). TP1 reporting exists so it can be backtested later.

Setups require non-zero band width and valid ATR.

## Multi-timeframe bias
TF bias = +1 if `Close > MA50` and mid-BB slope > 0; -1 if both opposite; else 0 (neutral).
Signal passes when **no** configured bias TF opposes and **at least one** agrees (`require_htf_alignment`).
Scalping: M5 setup, bias M15+H1. Intraday: M15 setup, bias H1+H4. All configurable.

## Levels (shared by all models)
- Entry reference = close of signal bar; backtest fills at next bar open (+spread, +slippage).
- SL = highest high (SELL) / lowest low (BUY) of the last `sl_lookback` (5) bars +/- 0.25 ATR, minimum 0.5 ATR, maximum 4 ATR.
- TP2 = opposite BB band at signal time. TP1 = mid-BB if >= 1R away and before TP2, else 1R.
- **Signal rejected if RR(TP2) < 2.0.** Outcome = whichever of SL/TP2 is hit first (TP1 recorded as a flag).
  Same-bar SL+TP => SL (conservative).

## Confidence score (Model A) - transparent additive table
Base: reentry 55, mhv 50, momentum 40, extreme 35. +10 any bias TF aligned (+10 more if all), +10 RR>=3 (+5 if >=2.5),
+5 normal volatility, +10 regime trending in signal direction. Cap 100. Grades: A+ >= 80, A >= 65, B >= 50, else NO TRADE.
These weights are **heuristics, not fitted**; the research engine reports whether grades actually separate outcomes.
