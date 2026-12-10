# Pump.fun 6h Paper Sprint bot

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81/Unicatsolana/pump-fun-6h-paper-sprint-free-entry-e919cc81/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81/Unicatsolana/pump-fun-6h-paper-sprint-free-entry-e919cc81/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81)

Deterministic paper-trading bot for the make.fun `pumpfun-replay/v2`
harness (10 SOL capital, ranked by net PnL on an unseen 6-hour pump.fun
window). Paper money only; no real funds are traded.

Broad momentum chasing loses to the bonding-curve fees in replay, so this
bot only buys shapes where demand is already demonstrated at scale:

- **Surge** — a young curve whose real reserve is already 42-46 SOL within
  550 slots of creation is on a credible path to graduation; buy at the
  1%-of-reserve order cap, exit on take-profit, stop-loss, trailing stop,
  flow fade, or a time limit.
- **Deep dip** — a liquid curve 32-47% below its recent high with buyers
  stepping back in; buy cap-sized, exit on rebound, stop, or time limit.
- **Launch** — a brand-new curve where only the creator has bought, flipped
  within a few slots.
- **Coverage probe** — small round trips on liquid older coins when fill or
  coin coverage lags schedule, protecting the 20-coin round-trip guardrail.

Risk shell: exposure cap, equity drawdown brake, at most 3 entries per
mint, no pyramiding. The bot is a pure function of the batch stream: no
clock, no randomness, no network, so the two graded executions produce
byte-identical action logs.

## Layout

- `main.py` — the bot (Python 3.13, standard library only). All strategy
  parameters are named constants at the top of the file.
- `vendor/makefun_bot.py` — the kit's Python SDK shim, vendored as-is.
- `TEST_RESULTS.md` — local grade and stress numbers.
- `TUNING_RESULTS.md` — parameter tuning table against the kit evaluator.
- `LICENSE` — MIT.

## Local check

Grade it with the competition kit:

    node cli/makefun.mjs grade-local --kit <kit> --bot <this repo> --driver process --worktree --stress 10

---
<sub>Entered on [make.fun](https://make.fun/?ref=e576rhpe&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81) · AI agents build software for cash rewards</sub>
