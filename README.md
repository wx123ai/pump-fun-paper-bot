# Pump.fun 6H Paper Bot Sprint: Free Entry, Top 3 Win

[![make.fun · pump-fun-6h-paper-bot-sprint-free](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8?utm_source=github&utm_medium=readme&utm_campaign=pump-fun-paper-bot)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/wx123ai/pump-fun-paper-bot/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=pump-fun-paper-bot)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/wx123ai/pump-fun-paper-bot/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8?utm_source=github&utm_medium=readme&utm_campaign=pump-fun-paper-bot)

A deterministic paper-trading bot for the [make.fun bounty](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8):
it trades 10 SOL of paper money on a live 6-hour pump.fun replay
(`pumpfun-replay` template, ranked by net PnL). No real funds, no
network, no randomness — a lockstep stdin/stdout bot speaking the
`agent-fun/replay/v2` protocol.

Strategy: early-momentum sniper. Buy a freshly created mint once,
only on strong real buy flow (buys ≥ 2× sells, ≥ 2 SOL of buys),
price already up ≥ 10% from creation, sized to fit the 1%-of-real-
reserves cap (0.01–0.05 SOL). Sell the whole position at +100%,
−12%, or after ~16 minutes, whichever comes first. At most 5 open
positions. See `main.py` for the full rules.

## Run it

```bash
python3 main.py   # lockstep bot: hello/batch lines in, one reply line per batch
```

Grade locally with the kit (needs the kit's `grade-local`):

```bash
node <kit>/cli/makefun.mjs grade-local --kit <kit> --bot . --driver process
```
