# Cycle Board: Bitcoin and economic cycle dashboard

English | [简体中文](README.zh-CN.md)

This is a working Bitcoin and economic cycle dashboard for people who track macro and crypto markets. It uses public macro, rate, commodity, and crypto history to compute where the present sits in a cycle and what has happened more often after similar episodes, then draws Chinese charts. The code, definitions, calculated results, and charts are in this archive. Vendor data files are not bundled; the program downloads them when you run it.

Public maintainer identity: [Balance0014](https://github.com/Balance0014) · [X](https://x.com/balance0014)

Prefer to ask in plain words? With the [crypto research skills](https://github.com/Balance0014/crypto-research-skills), Claude Code and other AI agents read this board's published data and tell you where the Bitcoin cycle stands, with sources.

## Not investment advice

"Up", "down", and "useful" only describe how often something happened in a historical sample. They are not a promise of future returns and not a recommendation to buy or sell. Samples change, indexes are revised, and some series are short. Do not trade on this.

## Install

Python 3.11 or newer, and Chrome or Chromium that can render charts. For Chinese glyphs, install Noto CJK or WenQuanYi.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Dependency versions are pinned in `requirements.txt`. `xlrd` reads Shiller's `.xls`; `certifi` supplies CA certificates. Their licenses are in `NOTICES.md` and are not covered by the MIT license.

## What ships

You can read these with no network:

- `results/`: the calculated results, including the approved snapshot in `results/approved/`
- `看板/`: 15 charts, each with a hover note of the same name
- `data/sources.json`: source names, URLs, row counts, date ranges, and checksums. It is a registry, not the price series themselves
- `改动记录.md`

Not in the archive, so you cannot recompute everything offline from this package alone:

- `data/raw/`: the raw files from FRED, Shiller, Coin Metrics, the World Bank, and the IMF
- `data/xen_state.json`: the xen.pub page snapshot

## Recompute from public sources

A live recompute downloads each public series listed in `pipeline/fetch.py`, then checks them against a second source: US Treasury daily yields and Coinbase public daily candles. It uses no API key and does not contact xen.pub. Read `DATA.md` first.

```bash
.venv/bin/python -I pipeline/run_all.py
```

Order: download, second-source check, calculate, compare with the approved snapshot, draw, accept. A local run writes previews under `build/预览/` and leaves the shipped `看板/` charts in place. `看板/` is updated only when `GITHUB_ACTIONS=true`.

`--offline` reads only the files already in `data/raw/` and never falls back to downloading. A missing file is recorded as "not fetched this time"; boards that need it keep their previous version and the rest are recomputed as usual:

```bash
.venv/bin/python -I pipeline/run_all.py --offline
```

This is not a claim that every number is reproducible from an empty directory. Cycle boards can be recomputed from the public downloads. XEN's live calibration cannot: it depends on xen.pub snapshots that are not bundled, the program does not fetch xen.pub, and the shipped XEN result table stays in place, marked as not recalibrated.

## One failure stays local

A missing download, a silent host, a board that cannot be calculated or drawn, or a board that fails its own acceptance check: only that board keeps its previous result and chart, and every other board updates as usual. Which board, why, and since when is written to `results/broken.json` and to the 「出错」 (errors) field of `看板/状态.json`. Only a failure of a check shared by the whole board fails the entire run.

- Downloads are time-boxed (`TIMEOUT`, `PER_TRY`, `BUDGET`, and `HOST_FAILS` in `pipeline/fetch.py`): two consecutive failures on the same host stop further attempts to it for this run, and all downloads together take at most 8 minutes.
- Each second-source check runs on its own: if the other side is unreachable or returns no data, it is recorded as "not checked", not as "mismatch".
- A series that has gone unpublished for longer than its own release rhythm allows (`fetch.MAX_AGE`), or a source that revised old history, is written to 「数据问题」 (data problems) and does not block other boards. A revised-history warning keeps being reported until someone has reviewed it: `.venv/bin/python -I pipeline/fetch.py --ack`. Series whose old values the publisher routinely recomputes are marked `"会重估": True` in `SERIES` and are not reported.

Fault-injection self-test (about 20 minutes, fully offline, run in temporary clones and leaves this directory untouched; it needs `data/raw/` from one online run first):

```bash
.venv/bin/python -I pipeline/selftest.py
```

## Optional synthetic check

It downloads nothing and changes neither `results/` nor `看板/`:

```bash
.venv/bin/python -I tests/test_public_smoke.py
```

The curves in `demo/synthetic.py` are labeled synthetic and are for tests only. `run_all.py` does not read them, and they do not replace any real series.

## Review

```bash
.venv/bin/python -I pipeline/review.py
.venv/bin/python -I pipeline/review.py --approve "title within 40 characters" "details"
```

A blank approval is rejected. Approval prepends an entry to `改动记录.md`.

## macOS menu bar

macOS only; it needs the Swift compiler. `bash app/build_app.sh` installs the app to `$HOME/Applications/美国四年周期.app` and installs a LaunchAgent that opens it at login. If the program crashes, the system restarts it; if you quit it by hand, it stays quit. The menu reads the directory `$HOME/Library/Application Support/经济周期看板-菜单副本` (clone this archive there and set your own git remote). The app runs `git fetch` and `git reset --hard origin/main` against that remote. No repository URL or credential is embedded.

The menu bar icon raises its own alarms. It reads only `看板/状态.json` and today's date, with no outside service:

- Red with ⚠︎: the automatic update has not succeeded for more than 2 days; a board has kept its previous version for 2 days in a row; this machine has failed to sync for 2 days (the red text says it is local); or a second-source check really ran and did not match.
- Orange with ⚠︎: a board kept its previous version in this run; a series has gone stale, was not fetched this time, could not be second-source checked, or the source revised old history; a cloud run failed; or a conclusion is waiting for review.
- Orange without ⚠︎: a market signal (for example, Bitcoin falling below its 200-week average). The dropdown states the conclusion directly.

## Maintenance

The last line of the menu dropdown reads 「跟维护助手说……」 ("tell the maintainer assistant ..."). Match it to the case below. The cause is written in the 「出错」, 「数据问题」, and 「云端失败」 fields of `看板/状态.json`; for the full error text, search the Actions run log for 「⚠︎」.

**Case 1: red.** Run `gh run list --workflow daily.yml -L 5`, then `gh run view <run-id> --log-failed` for the failed run. For 「本机已 N 天没同步下来」 (this machine has not synced for N days): run `git fetch origin main` in the menu copy directory and read the error (network or login). For 「某题目已 N 天没更新」 (a board has not updated for N days): investigate that board as in Case 2. For a second-source mismatch: read `results/crosscheck.json`, and first check whether the other side revised old history. Do not loosen the threshold.

**Case 2: orange, a board did not update or a series has a problem.** 「这次没取到」 (not fetched this time) that appears for one run needs no action; if it lasts several days, the source most likely changed its URL or format, so fix that entry in `SERIES` in `pipeline/fetch.py`. 「停在某天」 (stuck on a date): go to the source page and check whether it really has not published new data. 「算不出（缺数）」 (cannot calculate, missing data): the source lacks some month or day, so change that board's program to skip it and say so; never fill in numbers. 「出不了图」 (cannot draw): usually the page is too tall, so shorten the text. 「来源改了旧数据」 (source revised old data): after reviewing, run `.venv/bin/python -I pipeline/fetch.py --ack` and commit `data/sources.json`. 「第二来源没核成」 (second source not checked) that appears for one run needs no action. 「云端某一班没跑成」 (a cloud run failed): read the log as in Case 1.

**Case 3: a conclusion is waiting for review.** See "Review" above.

**Case 4: XEN did not update.** The public edition does not fetch xen.pub, so XEN stays on the table in the archive. This is normal.

After changing error handling (`run_all`, `render`, `acceptance`, `fetch`, `crosscheck`), run the self-test; all of it must pass. Never loosen a check or fill in numbers by hand just to get past acceptance.

## The workflow is off by default in forks

This repository updates itself twice a day, at 23:17 and 05:17 UTC (7:17 and 13:17 Beijing time; the second run is a backup), from the `schedule` in `.github/workflows/daily.yml`; it can also be run by hand with `workflow_dispatch`. GitHub does not run scheduled workflows in forks by default, so a fork stays manual until you enable Actions there. If a run fails entirely, its last step records 「云端失败」 (cloud run failed) in `看板/状态.json`, so the menu shows it at once. The workflow uses the repository's own `GITHUB_TOKEN`. No secret is stored in the file.

## Definitions

The Chinese definitions, the word list, acceptance rules, and topic notes are in `METHODOLOGY.md`. Changing a definition means editing `pipeline/defs.py` and passing review.

## FAQ

**Where are we in the Bitcoin cycle?**  
The board answers with history, not a forecast: Bitcoin's price against its 200-week moving average, how far it is below the cycle top, how long past cycles took from halving to top and from top to bottom, and how often the price was higher a year after a drop below the 200-week average. The latest reading is the chart [`看板/比特币周期/01 比特币这一轮走到哪.png`](<看板/比特币周期/01 比特币这一轮走到哪.png>) (in Chinese) and `results/board4.json`. It's a dated snapshot; run the pipeline for today's numbers.

**What does the Bitcoin 200-week moving average show here?**  
Whether the price is above or below it now, and what happened after past drops below it. Bitcoin's history is short, so many cells show counts instead of probabilities.

**Is the Bitcoin four-year cycle over?**  
The board doesn't say whether a pattern will continue. It shows how each past cycle compared on timing and depth, so you can see how far the current one fits, and it shows a pattern only if it clears the bar set in `pipeline/defs.py`.

**What else does it track besides Bitcoin?**  
The US four-year (presidential) cycle, recession signals and the business cycle, rate hikes, financial conditions, oil and gold, from FRED, Shiller, Coin Metrics, the World Bank and the IMF. Each topic has its own folder of charts under `看板/`.

**Is there a macOS menu bar app?**  
Yes, macOS only. It reads the board's status file and turns red or orange when an update fails or a market signal fires, such as Bitcoin falling below its 200-week average. See [macOS menu bar](#macos-menu-bar).

**Is this investment advice?**  
No. Every number is a count from historical samples, not a prediction or a reason to buy or sell.

## License

The author's code is MIT, see `LICENSE`. Data terms, source restrictions, and third-party notices are separate, in `DATA.md` and `NOTICES.md`. MIT does not cover data and does not mean any source endorses this project.

## Limits

- A pattern goes on a board only if it clears `EDGE` in `pipeline/defs.py`; patterns that do not stay in the detail tables only.
- A monthly average price is not the same number as the price on a given day. The gold and oil tables are monthly averages.
- The financial-conditions index revises its history every week, so backtests carry hindsight.
- Bitcoin and XEN samples are short, so many cells give no probability.
- XEN live calibration depends on day-by-day xen.pub snapshots. The public edition does not bundle them and does not request xen.pub. The shipped XEN chart is the one calculated at release time and cannot be recalibrated without the snapshots. See `DATA.md`.

---

<!-- more-from:start -->
## More from Balance Zhao

Open-source tools by [Balance Zhao](https://github.com/Balance0014), an AI and crypto creator who researches post-quantum blockchains. New tools are posted on [X @balance0014](https://x.com/balance0014).

- **Crypto research:** [Post-quantum blockchain map](https://github.com/Balance0014/post-quantum-blockchains) · [Rug-pull and honeypot checker bot for Telegram](https://github.com/Balance0014/telegram-rug-checker) · **Bitcoin and economic cycle dashboard** (this repo)
- **Claude Code and AI agents:** [Claude Code Stop hook that checks "done" claims](https://github.com/Balance0014/claude-code-claim-check) · [Claude Code token usage report and /clear reminder](https://github.com/Balance0014/claude-code-when-to-clear) · [One-person AI company playbook](https://github.com/Balance0014/one-person-ai-company)
- **AI video and content:** [Explainer video skill for coding agents](https://github.com/Balance0014/source-to-explainer-video) · [AI pet video storyboard skill](https://github.com/Balance0014/ai-pet-short-video-director) · [Translate English videos to Chinese subtitles](https://github.com/Balance0014/video-translation-x-post) · [Trending GitHub projects to X posts](https://github.com/Balance0014/github-to-x-posts)
- **Finding users:** [Reddit lead finder Chrome extension](https://github.com/Balance0014/reddit-lead-finder)
<!-- more-from:end -->
