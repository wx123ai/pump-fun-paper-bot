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

## Test 2 — grade-local v1 (early-momentum: TP +40% / SL -25%)

`grade-local --driver process` on the dev window (128058 events):
net PnL **-2.53 SOL**, 1107 fills over 554 coins, 554 round trips,
win rate 21.3%, max drawdown 25.6%, guardrails met. Losing: chasing
after a +5% run-up with a wide stop loses to the fade.

## Test 3 — grade-local v2 (stricter entry, TP +100% / SL -12%)

Net PnL **≈ -1.84 SOL** (at 2x fees -2.40 SOL), 866 fills over 433
coins, 433 round trips, win rate 11.1%, max drawdown 19.6%,
guardrails met. Still losing: the wide take-profit rarely lands.

## Test 4 — synthetic lockstep replay, v3 sniper (2026-12-09)

Same hand-built stream as Test 1, but with 3 distinct buyers (the
v3 buyer-count filter allows at most 4; a 6-buyer variant is
correctly skipped). Result: exit 0; batch 0 buys 17100000 lamports;
batch 2 sells all 500000 tokens at the +50% mark (TP +15%
triggered). A 6-distinct-buyer launch is skipped by design.

## Test 5 — grade-local v3 (launch sniper)

(TODO: fill in after running `grade-local`.)
