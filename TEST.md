# TEST.md — pump-fun-paper-bot

## Test 1 — syntax + synthetic lockstep replay (2026-12-09)

Fed `main.py` a hand-built stream: hello (10 SOL capital, max 5 open
positions), a batch with a CreateEvent plus 6 buys of 0.3 SOL each
pushing the price from 30 to 33 SOL, a batch reporting the buy fill,
then a batch with the mark price +50% over entry, then done.

Result: exit code 0, no stderr.
- Batch 0 reply: one buy, `quote_lamports: 17100000` (0.0171 SOL =
  0.95% of the 1.8 SOL real reserves — inside the 1% cap, above the
  0.01 SOL minimum round trip).
- Batch 1 reply: no orders (position held, no trigger).
- Batch 2 reply: one sell of the full 500000 tokens (take profit
  +40% triggered by the +50% mark).
- Bot exited cleanly on `done` with no reply to it.

## Test 2 — grade-local (dev window)

(TODO: fill in after running `grade-local` — net PnL, fills,
distinct mints, max drawdown, top-3-coins share.)
