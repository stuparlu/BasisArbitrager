# Plan

## Done
- Read-only CEX/DEX price-gap monitor: Bybit, Binance (spot) and Jupiter quotes, per-user watchlists, net gap after taker fees, bounded price history.

## Later: prediction model
A directional/price prediction model will be built later, once the collected history (`quote_history`) is long enough to train and validate on.

- An earlier directional test showed no tradable edge after fees, so the model must beat fees and slippage out of sample before it is used.
- Dependencies for it (numpy, pandas, scikit-learn) were removed from `backend/requirements.txt` while unused; add them back when the model work starts.
- Keep it read-only first: signals and backtests, no order placement.
