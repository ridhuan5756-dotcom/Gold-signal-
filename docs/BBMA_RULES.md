# BBMA rule specification (as implemented) and open ambiguities

**Two rule profiles**, switched by `[bbma] profile` in `config/default.toml`:

| Profile | What it is | Used by |
|---|---|---|
| `repo_v1` (default) | the original rules of this repo, unchanged; written from memory, **not** checked against sources | `A_BBMA`, `B_HYBRID` |
| `oa_sop` | the published Oma Ally SOP rules (section "Profile oa_sop" below) | `A_BBMA` / `B_HYBRID` when `profile = "oa_sop"`; `A_BBMA_OA` always |

Oma Ally's own material was **not** found online; every source is a student, a reseller or a summary. A rule marked
*documented* means those sources state it, not that Oma Ally signed it, and not that it makes money.
`tests/test_repo_v1_parity.py` checks `repo_v1` still produces the same signals and trades bar for bar.

All rules evaluate **closed candles only**. Indicator value at bar *i* uses bars <= *i*. BUY rules are the exact
price-mirror of SELL rules (verified by test), so only SELL is written out.

## Indicators (both profiles)

BB 20/2 on close, MA5/MA10 High and Low as LWMA and MA50 as EMA of close are **documented** (S1, S2, S3, S4, S5, S10).

| Item | Default | Configurable | Note |
|---|---|---|---|
| Bollinger Bands | SMA(close,20), 2.0 population std | period, dev | MT5 uses population std |
| MA5 High / Low | LWMA(5) of High / Low | period, type (sma/ema/lwma/smma) | variants use SMA/EMA/LWMA - **ambiguity #1** |
| MA10 High / Low | LWMA(10) of High / Low | same | |
| MA50 | EMA(50) of Close | same | |
| ATR | Wilder 14 | period | used only for tolerances / stops |
| Mid-BB slope | mid - mid[5 bars ago] | bars | used for HTF bias |

## Profile repo_v1: setups (SELL; BUY mirrored)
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

---

# Profile oa_sop (SELL written out; BUY is the exact mirror)

**Close-based only.** A signal never comes from a wick piercing a band or an MA. (A stop-loss or take-profit *fill*
is a price touch, as in any trade.) Source keys S1-S12 are listed at the end. **D** = documented, **A** = assumed here.

## Events (per candle, per timeframe)
| Event | Definition used | Mark |
|---|---|---|
| EXTREME | MA5 High above Top BB. A signal, not a setup | D (S1-S5, S7) |
| MAGIC_EXTREME | MA5 High and MA10 High both above Top BB | D (S1-S5) |
| REVERSE | first bearish close inside the band within `reverse_window` (3) candles of the Extreme | D that it is needed; **A** what exactly it is |
| RETEST | a close back above the reverse candle's close (into its body) within `retest_window` (5) candles | D (retest at MA5 or the reverse body); **A** body only, the window |
| CSA | close below MA5 Low and MA10 Low; the first one since price last closed above both MA Highs | D (S2-S8); **A** "first" reset |
| CSAK | Candlestick Arah Kukuh: the first close past MA5, MA10 **and** mid BB (reset also by a close above mid BB). On by default; never an entry by itself | D (S2-S4, S6-S8); **A** reset |
| CSM | momentum candle: close outside the band | D (S1, S2, S4, S6, S9) |
| MHV | Market Hilang Volume (strength, not tick volume): see below | D core; **A** details |
| ZZL (state) | close below EMA50, MA5/MA10 High and Low below mid BB, mid BB below EMA50, close not above MA5/MA10 High. A trend zone, **not** a take-profit | D (S2, S3, S12) |

## Setups that can enter (`entry_setups = ["reentry", "mhv", "extreme"]`)
**Extreme** - Extreme, then reverse, then retest; entry on the retest candle, once per run of extreme candles.
A close outside the band (momentum) cancels whatever is waiting (D; **A** that "active" means this).
`extreme_tp`: `opp_ma5_touch` (default, S3) | `opp_ma5_ma10` (TP1 MA5, final MA10) | `mid_bb_cap` (MA10, at most mid BB,
S2/S4). `extreme_rr_filter` (default off): the documented TP rarely gives 2R (D that TP is mandatory). While it is off the
setup still needs `unfiltered_min_rr` (1.0): **A**, not from the SOP.

**MHV** - after an Extreme, a *new* push that does not close outside the band, then reverse, then retest, all within
`mhv_window` (10) candles of the last Extreme candle (D core). "New push" = price first closed below the reverse
candle's close, then a bullish candle closed at least `mhv_push_frac` (0.5) of the way from mid to Top BB (**A**).
`mhv_require_csa` (default false; S2 vs S1): wait for a CSA, then a retest.
`mhv_exit`: `mid_bb` (default, S7) | `hold_while_outside` (aim for the far band; while candles close outside it keep
holding, leave at the first close back inside; S4). `mhv_rr_filter` (default off, **A**).
While it is off the setup still needs `unfiltered_min_rr` (1.0): **A**, not from the SOP.

**Minimum RR for Extreme and MHV** (`unfiltered_min_rr = 1.0`, **A**) - measured to the final target
(`hold_while_outside`: the far band). It is checked on the signal and again at the next-bar fill after spread and
slippage, so a signal at exactly 1.0 can be cancelled as "entry missed". The live scanner and the backtest share
`trade_rules()`.

**Reentry** - trend-side entry on a pullback into the MA5/MA10 High zone (S1-S4, S6, S8).
- `reentry_prereq`: `csak` | `csm` | `either` (default) | `both`, within `reentry_window` (30) candles (S3 vs S4/S8).
- `reentry_zone`: `ma5_ma10` (default) | `ma5_ma10_midbb` | `midbb_only`; mid BB within `confluence_tol_atr` (0.5) of
  the zone counts as confluence (+5 confidence). The tolerance is **A**.
- No close through MA5/MA10 since the CSAK/CSM (D).
- `reentry_min_pullback` 3 candles, 2 on D1 and above (D, S1/S2), counted from the trend's lowest close (**A**).
- `reentry_entry_candle`: `second` (default: the first candle validates, the second is the entry; S1, S2) |
  `first_retest` (S3).
- One entry per pullback (**A**). The first reentry after a CSAK / fresh CSM is labelled **FULL_SETUP** (S2, S5).
- `reentry_only_in_zzl` (default false).

**Momentum** - a signal by default. `momentum_entry = true` makes a first close outside the band an entry, if the band
is wider than `expansion_bars` (3) candles ago (`momentum_needs_expansion`, **A** measure). No line is left to aim at
beyond the band, so its target is the minimum RR (**A**).

**Flat band** - band width below `flat_band_atr` (2.0) x ATR: no reentry or momentum entry. Sources give FX pips
(10-20, S4), which do not carry over to gold; the threshold is **A**.

## Multi-timeframe (`mtf_mode`)
- `bias` (default): the same higher-timeframe bias filter as repo_v1.
- `htf_zone_ltf_trigger`: the highest bias timeframe (H1 scalping, H4 intraday) must show a reentry zone or ZZL on the
  same side in its last 3 candles; the base timeframe triggers on an Extreme entry, an MHV entry or a CSAK
  (`entry_setups` is not used). D (S3) as an idea; **A** the windows and the choice of timeframes. D1/W1/MN trend
  (S2, S4) is **not** checked: the scanner does not load those frames.

## Stop loss and targets
- `sl_mode = "bar5_atr"` (default, as repo_v1) or `"reverse_candle"`: beyond the reverse/push candle (reentry: the
  entry candle) plus the spread. No stop rule was found in Oma Ally material: **A** (S11, S12).
  Both keep the 0.5-4 ATR limits.
- A moving target (MA5, MA10, mid BB, far band) is read from the previous closed candle. The signal message shows the
  level at signal time. If it drifts past the entry price the trade closes there at a loss.
- Backtest and live tracking share `gbi/signal_engine/lifecycle.py::step`.

## Confidence (oa_sop) - heuristic, not fitted (**A**)
Full setup 70, reentry 60, MHV 55, HTF-mode CSAK trigger 55, Extreme 50, momentum 50; +10/+20 higher timeframes
aligned (+15 in zone mode); +5 mid-BB confluence; +5 Magic Extreme.

## Forward recording
Judge `oa_sop` on **forward** data only; it was not tuned on the real history already reviewed, and nothing promotes a
variant automatically. `--record` models are stored and tracked, and no signal or trade message is sent for them (they
do appear, per model, in the daily / weekly summary). To record both profiles beside the normal scanner, in their own
database:

    .\scripts\record_profiles.ps1

To keep it running across restarts, register it as a Windows task from a separate copy of the repo (it writes that
copy's `.env` without a Telegram token). It applies the same news blackout as the main scanner by reading that
scanner's `data/calendar.csv` (`GBI_SHARED_CALENDAR`, read-only), so the main scanner has to keep running. Weekly figures per model: `python main.py summary --period weekly` in that copy.

    .\scripts\autostart_recorder.ps1 -DataDir <data folder> -EnvFile <main .env>

## Open questions (from the research doc)
The 5 MHV types S1 mentions but does not list; the official stop-loss rule; the exact reverse candle; whether Reentry
needs CSAK and CSM or either; flat-band and band-expansion thresholds; no source for any "Diamond" setup.

## Sources (opened 2026-12-15)
| Key | Source | Kind |
|---|---|---|
| S1 | https://in.tradingview.com/script/azoFriT7-Bollinger-Bands-Moving-Average-BBMA-Oma-Ally | script description |
| S2 | https://www.slideshare.net/slideshow/bbma-oma-ally-lengkap-panduan-mudah-pasar-fx/266317676 | Malay course slides |
| S3 | https://www.studocu.com/my/document/sekolah-menengah-kebangsaan-lohan-ranau-sabah/social-physolgy/sop-trading-bbma-strategies-and-setup-guide/141111375 | Malay SOP |
| S4 | https://barometerforex.blogspot.com/2018/06/ulasan-tentang-indi-bbma.html | Malay blog |
| S5 | https://kelasjutawantrader.com/mengenal-metode-bbma-strategi-trading-dari-oma-ally/ | Indonesian article |
| S6 | https://medium.com/@pemuladagang/panduan-indikator-bbma-oam-dasar-abd1aa79769a | Indonesian article |
| S7 | https://videohighlight.com/v/KzFH4EhprHE | AI summary of a video |
| S8 | https://www.mql5.com/en/market/product/84020 | indicator listing |
| S9 | https://in.tradingview.com/script/Why0bIJY-BBMA-OA-AI-GPT-5 | AI-written script description |
| S10 | https://www.tradingview.com/script/lbE2abaN-BBMA-Bollinger-Band-Moving-Average/ | script description |
| S11 | https://www.forexfactory.com/thread/post/12370655 | forum, personal variant |
| S12 | https://tr.tradingview.com/chart/CADJPY/WVJz3mhP-CADJPY-Possible-Long-Position-BBMA-OA-ReEntry-Zone-Zero-Loss | trade idea |
