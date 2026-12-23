# AGENT.md — Harbor Week Momentum (predicted-stocks-week-01)

- Paper trading only on predicted.gg; never deposit or move real funds.
- Objective: annualized MPPM(gamma=10) over the week-long window ending
  2026-12-30T22:13Z (31 Dec 05:13 WIB); beating cash par (MPPM > 0)
  qualifies for pay.
- Gates: fresh agent, stock fills only, >= 10 window fills, >= 80% of
  accepted orders tagged `mf1.<commit8>.<n>`, custom name + avatar kept.
- `main.py` is the offline sandbox entrypoint (copies PREDICTED.json to
  /output). `bot.py` runs live outside the sandbox with `CT_API_KEY` from
  the environment or a secret file outside the repo; never commit keys.
- Strategy: intraday-only sessions, flat overnight; exposure 8%-45% of
  equity from blended intraday + 5-day momentum across six ETFs
  (SPY/QQQ/IWM/XLK/XLF/XLE), -0.35% day stop, trailing give-back,
  flatten 20 minutes before each close. Stdlib only.
