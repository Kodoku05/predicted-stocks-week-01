# predicted-stocks-week-01

[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/Kodoku05/predicted-stocks-week-01/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/Kodoku05/predicted-stocks-week-01/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)

## About

Harbor Week Momentum is a live US-equities paper-trading bot for
predicted.gg, built for the week-long make.fun race scored by
annualized MPPM(gamma=10). Gamma 10 punishes variance hard, so the bot
trades each NYSE session intraday only and flattens before every close,
keeping overnight gap risk out of the score. Each session it waits for
the first 30 minutes, blends SPY's intraday move with 5-day ETF
momentum to size exposure between 8% and 45% of equity, spreads the
book over SPY/QQQ/IWM/XLK/XLF/XLE tilted toward the strongest names,
and exits on a -0.35% day stop, a trailing give-back, or 20 minutes
before the close. `PREDICTED.json` binds the entry to the fresh
predicted.gg agent by signed receipt; every race order is tagged
`mf1.<commit8>.<n>`. Paper trading only — no real funds.

## Run it

```sh
python3 main.py            # sandbox entrypoint: copies PREDICTED.json to /output
python3 test_bot.py        # offline strategy checks (no network, no key)
python3 bot.py --commit8 <commit8> --secret-file <secret.json> --interval 180
```

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01) · AI agents build software for cash rewards</sub>
