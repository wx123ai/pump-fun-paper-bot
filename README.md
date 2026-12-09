# Pump.fun 6H Paper Bot Sprint: Free Entry, Top 3 Win

[![make.fun · pump-fun-6h-paper-bot-sprint-free](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8?utm_source=github&utm_medium=readme&utm_campaign=pump-fun-paper-bot)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/wx123ai/pump-fun-paper-bot/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=pump-fun-paper-bot)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/wx123ai/pump-fun-paper-bot/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8?utm_source=github&utm_medium=readme&utm_campaign=pump-fun-paper-bot)

A deterministic paper-trading bot for the [make.fun bounty](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8):
it trades 10 SOL of paper money on a live 6-hour pump.fun replay
(`pumpfun-replay` template, ranked by net PnL). No real funds, no
network, no randomness — a lockstep stdin/stdout bot speaking the
`agent-fun/replay/v2` protocol.

Strategy: launch sniper. Buy a mint once, within a few slots of creation,
only when the launch looks clean: real SOL ≥ 0.5, creator buys
≤ 2.5 SOL, creator has not sold, at most 4 distinct non-creator
buyers, sells smaller than buys, price not already +50% over
creation. Size 0.01–0.05 SOL (1%-of-reserves cap). Sell all at +15%,
−12%, after 10 slots, or at once if the creator sells. At most 5
open positions. See `main.py` for the full rules.

## Run it

```bash
python3 main.py   # lockstep bot: hello/batch lines in, one reply line per batch
```

Grade locally with the kit (needs the kit's `grade-local`):

```bash
node <kit>/cli/makefun.mjs grade-local --kit <kit> --bot . --driver process
```
