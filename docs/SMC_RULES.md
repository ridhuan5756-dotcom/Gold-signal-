# SMC / market-structure rules (as implemented)

SMC ("smart money concepts") is also non-canonical; this is one explicit, mechanical reading. Parameters in `SMCConfig`.
All logic is **non-repainting**: a swing pivot with `pivot_left=3 / pivot_right=3` is only used 3 bars after it forms.

| Concept | Definition |
|---|---|
| Swing high / low | bar whose High (Low) is strictly above (below) the previous L bars and >= (<=) the next R bars |
| HH/HL/LH/LL | new swing compared to the previous swing of the same kind |
| Equal highs/lows | consecutive swings within `eq_tol_atr` (0.10) ATR |
| BOS | close beyond the last unbroken swing **in the direction of the current trend** |
| CHOCH | close beyond the last unbroken swing **against** the current trend (trend flips) |
| Liquidity sweep | wick beyond an unbroken swing level but the bar **closes back inside** |
| Supply / demand zone | candle body/wick range of the swing pivot that started the impulse which produced a BOS/CHOCH; deleted when closed through |
| Premium / discount | `(close - swing_low)/(swing_high - swing_low)`; > 0.5 premium, < 0.5 discount |
| Support/resistance | last unbroken swing low/high (columns `ms_swing_low/high`) |

## Model B (hybrid)
Model A must first emit a valid signal. SMC then **only vetoes or adds score**: structure supportive (trend or recent
CHOCH), location (premium for sells / discount for buys, or inside zone), optional sweep. Each requirement is a config
switch (`b_require_*`). SMC can never create or rescue a signal (tested).

## Model C (pure SMC benchmark)
Entry = CHOCH (optionally BOS) on the base TF within `sweep_window` (10) bars after a liquidity sweep of the opposite
side. SL beyond the sweep extreme (+0.25 ATR). TP2 = nearest HTF swing in profit direction, **floored to 2R, capped at
4R**; TP1 1R. HTF structure must not oppose. Score table in `model_c_smc.py`.
The 2R floor is a modelling assumption (SMC targets are discretionary); it is applied identically in every test.
