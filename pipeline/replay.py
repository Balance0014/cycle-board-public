"""历史回放（12-09 加）：把整条流程放回历史上的某些日子再跑一遍，提前找出「碰到某种日子或行情才出事」的毛病。

11-18 上线以来出的事大多是「第一次碰到」：周末新鲜度误报、官方缺月份、月初席勒表是单日价、报警一响句子超字、
比特币一路创新低复核闸天天挂……根子是检查只查当天。回放把「今天」换成过去某天（含 datetime 的 today/now），
把原始数据截到那天那个时刻（世界时 6 点）当时看得到的部分，离线跑 run_all，逐日记下出了什么事。

用法（全程断网，不碰本目录：每一组在临时克隆里跑，跑完删掉）：
  .venv/bin/python -I pipeline/replay.py                       2018 年 1 月 1 日到今天每天都跑（约 1.5 小时）
  .venv/bin/python -I pipeline/replay.py --from 2025-10-01 --to 2025-12-31   一段日子每天都跑
  .venv/bin/python -I pipeline/replay.py 2020-03-16 2022-06-13  只回放这几天（每天前面自动多跑一天当「昨天」）
  选项：--jobs N 并行几组（最多 2，默认 2）；--out 目录 结果放哪（默认 build/回放）；--keep 不删临时克隆
不拖垮这台电脑：最低优先级（nice 19），最多 2 组，所有组同一时刻最多开 1 个浏览器；
大多数日子只算不出图，只有每月 1、2 日、12 月 31 日和报警响了或停了的那天真出图（量高度、查网页上的数字和悬停位置）。
结果：<out>/days.jsonl 每天一行；<out>/汇总.txt 按毛病归类。

怎么模拟「当时看得到的」（每条数据的公布节奏只在 visible() 写一处，参照 fetch.SERIES 的「公布」和真实下载记录）：
- 美联储数据库每天的数（纳指、标普日收盘、十年期、实际利率、利差、实际成交利率）：下一个交易日美国白天才贴，世界时 6 点看得到前一个交易日之前的；
  利率差、目标利率、币价：前一天的就有。原油日价每周三贴到前一天；金融状况指数周五的值下周三贴。
- 月度：利率、衰退月份、企业债下月第一个交易日；失业率预警跟就业报告（参考周后第三个周五，25 年停摆照真实日期）；
  物价每月 13 日（25 年 9 月、11 月、12 月照真实日期，10 月官方没有）；活动指数 22 日；世界银行金价第二个交易日；
  国际货币基金组织 12 日；油价月均第一个交易日后 3 天。
- 席勒表：每月 8 日左右更新，之前月份是月均，最新一个月是更新前一天的单日收盘。
- 衰退月份：照美国经济研究局真实宣布日期（20 年 6 月 8 日宣布 2 月见顶，之前最近几个月都是 0；21 年 7 月 19 日宣布 4 月见底，之前一直记在衰退里）。
- 第二来源：Coinbase、财政部按完整的真实数据回答当时已经收盘的日子（财政部当年存档要等第一个交易日贴出来）；国际货币基金组织、世界银行油价照公布节奏截断。
  油价核对要 2000 年起满 300 个月、比特币顶底要 4 个点：回放到 25 年、22 年底以前不够数，差都在容差里的不算对不上。
- 口径表里写死的未来知识按当时改回：减半日只留已经发生的（下次减半高度按个数算）。
- 验收里冻结的历史事件清单只认当时已经知道的那一段（多出的、改了的照样拦）；「纳指 2022 年跌了多少」这类已知事实那一年没过完不查。
- 「上一版」＝上一个回放日发布的结果（每跑完一天在临时克隆里提交一次，和云端一样）；复核闸拿上一个回放日的显示当已认可版。
- XEN 靠网站，不回放；出图日只量高度不截图（量过的同一页内容记下来复用），只算日不开浏览器、验收里查网页的几项跳过。
- 以太坊 2015 年 8 月才有数，20 年初以前四种年份不齐：回放里跳过图一「四种年份里都最高」那一步（现在不会再碰到）。
- 「来源改了旧数据」当天照常报，第二天前当有人核过（fetch.py --ack），不然以后每天都报同一件事。
模拟不了的：官方事后修订旧数（物价、活动指数、金融状况指数、衰退月份都是现在的版本）、标普日收盘只有最近 10 年、
第二来源和一手来源用的是同一份数（只验核对的逻辑，不验数对不对）。
"""
import bisect
import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable   # 用跑本程序的这个 Python（.venv 里的）
HOUR = 6                      # 世界时几点跑（云端两班定在 23:17、5:17，常晚几小时）
NET_OFF = {"HTTPS_PROXY": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9",
           "HTTP_PROXY": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9", "ALL_PROXY": "", "all_proxy": ""}
BOARDS = ("board1", "board2", "board3", "board4", "board5", "board6", "board7", "board0")
D = _dt.date


# ── 公布节奏 ────────────────────────────────────────────────
NBER = [(D(2020, 6, 8), D(2020, 3, 1), None), (D(2021, 7, 19), D(2020, 3, 1), D(2020, 4, 1))]   # (宣布日, 衰退起, 衰退止)
JOBS_LATE = {D(2025, 9, 1): D(2025, 11, 20), D(2025, 11, 1): D(2025, 12, 16)}   # 25 年政府停摆，就业报告推迟
CPI_LATE = {D(2025, 9, 1): D(2025, 10, 24), D(2025, 11, 1): D(2025, 12, 18), D(2025, 12, 1): D(2026, 1, 13)}
SHILLER_DAY = 8


def nxt_month(d, k=1):
    y, m = divmod(d.year * 12 + d.month - 1 + k, 12)
    return D(y, m + 1, 1)


class Clock:
    """某个假「今天」下，每条数据当时看得到哪些行。raw(key, metric) 给完整的真数据。"""

    def __init__(self, today, raw):
        self.T = today
        self.raw = raw
        self.bond = [d for d, _ in raw("dgs10")]          # 美联储公布日历（债市交易日）
        self.stock = [d for d, _ in raw("nasdaq")]        # 股市交易日

    @staticmethod
    def _after(cal, d):
        i = bisect.bisect_right(cal, d)
        if i < len(cal):
            return cal[i]
        d += _dt.timedelta(days=1)
        while d.weekday() >= 5:
            d += _dt.timedelta(days=1)
        return d

    def _first_biz(self, m, k=1):
        d = m - _dt.timedelta(days=1)
        for _ in range(k):
            d = self._after(self.bond, d)
        return d

    @staticmethod
    def _jobs(m):
        """就业报告：参考周（含 12 日那一周，周日到周六）之后的第三个周五。"""
        if m in JOBS_LATE:
            return JOBS_LATE[m]
        d = D(m.year, m.month, 12)
        sat = d + _dt.timedelta(days=(5 - d.weekday()) % 7)
        return sat + _dt.timedelta(days=6 + 14)

    def release(self, key, m):
        """月度数据第 m 月（每月 1 日）哪天公布（美国白天公布，世界时 6 点算第二天才看得到）。"""
        n = nxt_month(m)
        if key in ("fedfunds", "gs10", "tb3ms", "baa", "usrec"):
            return self._first_biz(n)
        if key == "sahm":
            return self._jobs(m)
        if key == "cpi":
            return CPI_LATE.get(m, D(n.year, n.month, 13))
        if key == "cfnai":
            return D(n.year, n.month, 22)
        if key == "gold":
            return self._first_biz(n, 2)
        if key == "gold_imf":
            return D(n.year, n.month, 12)
        if key == "oil":
            return self._first_biz(n) + _dt.timedelta(days=3)
        raise KeyError(key)

    def visible(self, key, rows):
        T = self.T
        if key in ("nasdaq", "sp500_daily"):
            return [(d, v) for d, v in rows if self._after(self.stock, d) < T]
        if key in ("dgs10", "dfii10", "baa10y", "dff"):
            return [(d, v) for d, v in rows if self._after(self.bond, d) < T]
        if key in ("t10y3m", "target_hi", "target_lo", "btc", "eth", "target"):
            return [(d, v) for d, v in rows if d < T]
        if key == "oil_daily":
            wed = T - _dt.timedelta(days=(T.weekday() - 2) % 7 or 7)
            return [(d, v) for d, v in rows if d < wed]
        if key == "nfci":
            return [(d, v) for d, v in rows if d + _dt.timedelta(days=6) <= T]
        if key == "sp500_monthly":
            return self.shiller(rows)
        out = [(d, v) for d, v in rows if self.release(key, d) < T]
        if key == "usrec":
            out = self.nber(out)
        return out

    def shiller(self, rows):
        """席勒表：每月 SHILLER_DAY 日左右更新；之前月份是月均，最新一个月是更新前一天的单日收盘。"""
        T, M = self.T, D(self.T.year, self.T.month, 1)
        newest = M if T.day > SHILLER_DAY else nxt_month(M, -1)
        upd = D(newest.year, newest.month, SHILLER_DAY - 1)
        daily = [(d, v) for d, v in self.raw("sp500_daily") if d <= upd and d >= newest]
        out = [(d, v) for d, v in rows if d < newest]
        if daily:
            out.append((newest, daily[-1][1]))
        return out

    def nber(self, rows):
        """衰退月份：照真实宣布日期，宣布之前最近的月份都是 0；宣布见顶、还没宣布见底时一直记在衰退里。"""
        T = self.T
        for said, a, b in NBER:
            if T <= said:   # 还没宣布（宣布当天美国白天，世界时 6 点还看不到）
                if b is None:
                    return [(d, 0.0 if d >= a else v) for d, v in rows]
                return [(d, 1.0 if d >= a else v) for d, v in rows]
        return rows


# ── 一天：假日期、截断数据，离线跑 run_all（在子进程里） ─────────────────
def run_day(repo: Path, today: D):
    real_date, real_dt = _dt.date, _dt.datetime
    now_utc = real_dt(today.year, today.month, today.day, HOUR, tzinfo=_dt.timezone.utc)

    class FakeDate(real_date):
        @classmethod
        def today(cls):
            return cls(today.year, today.month, today.day)

    class FakeDateTime(real_dt):
        @classmethod
        def now(cls, tz=None):
            n = now_utc.replace(tzinfo=None) if tz is None else now_utc.astimezone(tz)
            return cls(n.year, n.month, n.day, n.hour, n.minute, n.second, tzinfo=n.tzinfo)

        @classmethod
        def utcnow(cls):
            return cls.now(None)

    _dt.date, _dt.datetime = FakeDate, FakeDateTime
    os.chdir(repo)
    sys.argv = ["run_all.py", "--offline"]
    sys.path.insert(0, str(repo / "pipeline"))
    import fetch
    import defs as K

    orig = {"fred": fetch._parse_fred, "cm": fetch._parse_cm, "sh": fetch._parse_shiller, "wb": fetch._parse_wb,
            "imf": fetch._parse_imf}
    cache = {}

    def raw(key, metric="PriceUSD"):
        if (key, metric) not in cache:
            f = fetch.SERIES[key]["file"]
            b = (fetch.RAW / f).read_bytes()
            cache[(key, metric)] = (orig["sh"](b) if key == "sp500_monthly" else orig["wb"](b) if key == "gold"
                                    else orig["imf"](b) if key == "gold_imf" else orig["cm"](b, metric) if f.startswith("cm_")
                                    else orig["fred"](b))
        return cache[(key, metric)]

    clock = Clock(real_date(today.year, today.month, today.day), raw)

    def parse(key, metric="PriceUSD"):
        return clock.visible(key, raw(key, metric))

    def parse_wb(b, header="Gold"):   # 世界银行粉单里的原油列（原油第二来源）：和金价同一天公布
        return clock.visible("gold", orig["wb"](b, header))

    fetch.parse, fetch._parse_wb = parse, parse_wb

    def coinbase_close(product, day):
        if day >= clock.T:
            return None
        return dict(raw("btc" if product.startswith("BTC") else "eth")).get(real_date(day.year, day.month, day.day))

    def treasury_rates(year, cols=("10 Yr", "3 Mo")):
        first = clock._after(clock.bond, real_date(year, 1, 1) - _dt.timedelta(days=1))
        if year > clock.T.year or first >= clock.T:
            raise fetch.DownloadError("网站报错 404", f"par-yield-curve-rates-{year}.csv：HTTP Error 404: Not Found")
        sp = dict(raw("t10y3m"))
        out = {c: {} for c in cols}
        for d, v in raw("dgs10"):
            if d.year == year and d < clock.T:
                out["10 Yr"][d] = v
                if "3 Mo" in out and d in sp:
                    out["3 Mo"][d] = round(v - sp[d], 4)
        return out

    fetch.coinbase_close, fetch.treasury_rates = coinbase_close, treasury_rates

    def no_net(url, *a, **k):
        raise fetch.DownloadError("回放断网", url)
    fetch.http_get = no_net

    # 口径表里的未来知识按当时改回：减半日只留已经发生的（下次减半高度按个数算，见 defs.HALVING_BLOCKS）
    K.HALVINGS = [h for h in K.HALVINGS if h < clock.T]

    import xen
    xen.build = lambda: json.loads(xen.OUT.read_text())   # XEN 靠网站，回放不碰，沿用上一次的结果
    import render
    render.MAX_H = 750   # 本机字体比云端矮约 4 点：本机按 750 量（和本机预览同一条线），本机过了云端也过
    real_measure = render.measure
    mcache = Path(os.environ.get("REPLAY_MEASURE", repo / "build" / "量高"))
    mcache.mkdir(parents=True, exist_ok=True)

    def measure(body, name=""):
        f = mcache / hashlib.sha256(body.encode()).hexdigest()
        if f.exists():
            got = json.loads(f.read_text())
            if "错" in got:
                raise RuntimeError(got["错"].replace("NAME", name))
            return got["h"], got["tips"]
        import fcntl
        with open(mcache / ".一次一个浏览器", "w") as lock:   # 所有组共用一把锁：同一时刻最多开 1 个浏览器
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                h, tips = real_measure(body, name)
            except RuntimeError as e:
                if "超出范围" in str(e):
                    _atomic(f, {"错": str(e).replace(name, "NAME", 1)})
                raise
        _atomic(f, {"h": h, "tips": tips})
        return h, tips
    render.shoot = lambda html_text, h, out_png: Path(out_png).write_bytes(b"replay")   # 只量高度不截图
    if os.environ.get("REPLAY_DRAW") == "1":
        render.measure = measure
    else:   # 只算不出图（大多数日子）：不开浏览器；出的网页删掉，验收里查网页的几项（图上的数字、悬停位置、图高）这天跳过
        render.measure = lambda body, name="": (500, [])
        real_render = render.run   # 名字别和下面验收那段的 real_run 撞（同一个函数里会被改掉）

        def run_no_pages(broken=None):
            made = real_render(broken)
            for f in [*render.BUILD.glob("*.html"), *render.BUILD.glob("*__*.json")]:
                f.unlink()
            return made
        render.run = run_no_pages

    import crosscheck
    real_oil = crosscheck.check_oil

    def check_oil():   # 油价核对要 2000 年起满 300 个月（25 年才够）：回放到 25 年以前月数不够不算对不上
        r = real_oil()
        if r["通过"] is False and r["对比月数"] < 300 and abs(r["最大差"]) <= 0.06 and r["中位差"] <= 0.01:
            r["通过"], r["回放"] = True, "月数不够 300，回放造成"
        return r
    real_turns = crosscheck.check_btc_turns

    def check_btc_turns():   # 比特币顶底要 2015 年后至少 4 个点（22 年底才够）：回放到那以前点数不够不算对不上
        r = real_turns()
        if r["通过"] is False and len(r["明细"]) < 4 and all(abs(x["差"]) <= crosscheck.CRYPTO_TOL for x in r["明细"].values()):
            r["通过"], r["回放"] = True, "顶底不到 4 个，回放造成"
        return r
    swap = {real_oil: check_oil, real_turns: check_btc_turns}
    crosscheck.CHECKS = tuple((n, swap.get(f, f)) for n, f in crosscheck.CHECKS)
    if clock.T < D(2021, 1, 1):   # 以太坊 2015 年 8 月才有数：20 年初以前四种年份不齐，图一「四种年份里都最高」会除以 0。
        _young_eth()               # 现在四种年份都有了、以后只会更多，不会再碰到；回放里让这一步跳过，好测图一其余部分
    import acceptance
    _hist(acceptance, clock.T)
    artifacts = []
    real_check = acceptance.check

    def check(cond, msg):
        if not cond and _artifact(msg, clock.T):
            artifacts.append(msg)
            return
        real_check(cond, msg)
    acceptance.check = check
    fails_log = []
    real_run = acceptance.run

    def acc_run(today=None, skip=()):
        out = real_run(today, skip)
        fails_log.append([list(x) for x in acceptance.FAILS])
        return out
    acceptance.run = acc_run

    import importlib
    import traceback
    import run_all
    tbs = {}
    real_build = run_all.build

    def build(key, broken):
        mod = importlib.import_module(key)
        inner = mod.build

        def wrapped():
            try:
                return inner()
            except Exception:  # noqa: BLE001
                tbs[key] = traceback.format_exc(limit=-4)
                raise
        mod.build = wrapped
        try:
            real_build(key, broken)
        finally:
            mod.build = inner
    run_all.build = build
    if os.environ.get("REPLAY_EXEC"):   # 查毛病用：假日子、截数都装好以后，跑这个脚本代替整次更新
        exec(compile(Path(os.environ["REPLAY_EXEC"]).read_text(), os.environ["REPLAY_EXEC"], "exec"), {"__name__": "__replay__"})
        return
    try:
        rc = run_all.main()
    except Exception:  # noqa: BLE001
        rc = "崩了"
        tbs["run_all"] = traceback.format_exc(limit=-6)
    (repo / "build").mkdir(exist_ok=True)
    (repo / "build" / "回放当天.json").write_text(json.dumps(
        {"rc": rc, "验收": fails_log, "回放造成": artifacts, "出错细节": tbs,
         "减半": [h.isoformat() for h in K.HALVINGS]}, ensure_ascii=False, default=str))


def _atomic(f: Path, obj):
    tmp = f.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False))
    os.replace(tmp, f)


# 验收里冻结的历史事件清单：回放到过去某天，只认那天已经知道的那一段
FROZEN = {"REC_FROZEN": 100, "INV_FROZEN": 400, "BTC_ZONE_FROZEN": 10, "GOLD_BEAR_FROZEN": 400, "OIL_SHOCK_FROZEN": 420,
          "OIL_HIGH_FROZEN": 420, "RATE_EVENTS_FROZEN": 10}   # 值＝事件过去多少天以后一定要出现在清单里


def _young_eth():
    import importlib.util
    spec = importlib.util.find_spec("board1")
    src = Path(spec.origin).read_text()
    line = '        rate = {c: x[c]["up"] / x[c]["n"] for c in range(4)}\n'
    assert line in src, "图一 extremes 改了，回放的以太坊补丁要跟着改"
    src = src.replace(line, '        if not all(x[c]["n"] for c in range(4)):\n            return None, None\n' + line)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["board1"] = mod
    exec(compile(src, spec.origin, "exec"), mod.__dict__)


def _hist(acceptance, T):
    def day(x):
        x = x.split("~")[0][:10]
        return D.fromisoformat(x if len(x) == 10 else x + "-01")

    class Hist(str):
        grace = 0

        def __eq__(self, other):
            want, got = self.split(";"), [x for x in str(other).split(";") if x]
            if len(got) > len(want):
                return False
            for i, (a, b) in enumerate(zip(want, got)):
                last_rec = "~" in a and i == len(got) - 1 and a.split("~")[0] == b.split("~")[0]
                if a != b and not last_rec:   # 最近一次衰退还没宣布见底：起点对上就行
                    return False
            need = [x for x in want if day(x) + _dt.timedelta(days=self.grace) <= T]
            return len(got) >= len(need)

        __hash__ = str.__hash__

    for name, grace in FROZEN.items():
        h = Hist(getattr(acceptance, name))
        h.grace = grace
        setattr(acceptance, name, h)


def _artifact(msg, T):
    """回放到过去才会有的验收不过（不是程序的毛病）：已知事实那一年还没过完；减半前后回撤的冻结清单里有当时还没发生的减半。"""
    m = re.match(r"(纳指|比特币|以太坊)(\d{4}) 年涨跌应约 .*实际 None", msg)
    if m and int(m[2]) >= T.year - 1:
        return True
    if msg.startswith("减半前后回撤变了") and T < D(2024, 7, 20):
        return True
    if msg.startswith("以太坊 格子用了词表外的词「无数据」") and T < D(2021, 1, 1):   # 以太坊四种年份不齐（见 _young_eth）
        return True
    return False


# ── 一组：按日子顺序在同一个临时克隆里跑，每天跑完提交一次（＝发布），下一天的「上一版」就是它 ──
def git(repo, *a, check=True):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=check).stdout


def draw_day(day: D, alarms: set, prev_alarms) -> bool:
    """这天要不要真出图（开浏览器量高度、查网页）：每月 1、2 日，12 月 31 日，报警响了或停了的那天。别的日子只算不出图。"""
    return day.day in (1, 2) or (day.month, day.day) == (12, 31) or (prev_alarms is not None and alarms != prev_alarms)


def worker(repo: Path, days: list, out: Path, warm: D):
    env = {**os.environ, **NET_OFF, "GITHUB_ACTIONS": "true"}
    prev, prev_alarms = None, None
    with open(out, "a") as fh:
        def approve():   # 复核闸：上一个回放日的显示当已认可版
            for k, disp in (prev or {}).items():
                (repo / "results" / "approved" / f"{k}.json").write_text(json.dumps(disp, ensure_ascii=False, indent=1))
        for i, day in enumerate([warm] + days):
            approve()
            t0 = time.monotonic()
            cmd = [PY, "-I", str(repo / "pipeline" / "replay.py"), "--day", str(repo), day.isoformat()]
            r = subprocess.run(cmd, env=env, capture_output=True, text=True, cwd=repo)
            alarms = {a["报警"] for a in _read(repo / "看板" / "状态.json").get("信号报警") or []}
            drew = i > 0 and draw_day(day, alarms, prev_alarms)
            if drew:   # 退回上一天发布的样子，开浏览器重跑这天
                git(repo, "checkout", "-q", "HEAD", "--", "results", "看板", "data/sources.json")
                git(repo, "clean", "-fdq", "results", "看板", check=False)
                approve()   # 退回时认可版也退成了前天的，重写
                r = subprocess.run(cmd, env={**env, "REPLAY_DRAW": "1"}, capture_output=True, text=True, cwd=repo)
            prev_alarms = alarms
            rec = {"日": day.isoformat(), "暖身": i == 0, "出图": drew, "秒": round(time.monotonic() - t0, 1)}
            try:
                rec.update(json.loads((repo / "build" / "回放当天.json").read_text()))
                (repo / "build" / "回放当天.json").unlink()
            except (OSError, ValueError):
                rec.update({"rc": "没跑完", "日志": (r.stdout + r.stderr)[-3000:]})
            rec.setdefault("日志", [x for x in (r.stdout + r.stderr).splitlines() if "⚠︎" in x or "Traceback" in x or "Error" in x][:40])
            st = _read(repo / "看板" / "状态.json")
            rec["状态"] = {k: st.get(k) for k in ("数据截至", "第二来源核对通过", "待复核", "最新数据", "出错", "数据问题", "信号报警")}
            rec["broken"] = _read(repo / "results" / "broken.json")
            rec["核对"] = [[c["项目"], c.get("通过"), c.get("没核成")] for c in _read(repo / "results" / "crosscheck.json", [])]
            rv = _read(repo / "results" / "review.json")
            rec["复核"] = [[c["图"], c["位置"], c["原来"], c["现在"]] for c in rv.get("变动", [])]
            rec["高"] = {p.stem: _read(p).get("高") for p in (repo / "build").glob("board*__*.json")}
            rec["对现在"] = {}
            prev = {}
            for k in BOARDS:
                disp = _read(repo / "results" / f"{k}.json").get("显示")
                if disp is None:
                    continue
                prev[k] = disp
                for pg, g in disp.items():
                    if isinstance(g, dict) and isinstance(g.get("对现在"), dict):
                        rec["对现在"][f"{k}/{pg}"] = g["对现在"].get("字")
            if any("来源改了旧数据" in x.get("问题", "") for x in rec["状态"].get("数据问题") or []):
                # 当天照常报橙色；第二天前当有人核过（维护手册情况二：fetch.py --ack），不然以后每天都报同一件事
                subprocess.run([PY, "-I", str(repo / "pipeline" / "fetch.py"), "--ack"], cwd=repo, capture_output=True)
                rec["回放代人核过"] = True
            git(repo, "add", "-A", "results", "看板", "data/sources.json")
            git(repo, "-c", "user.name=回放", "-c", "user.email=replay@local", "commit", "-q", "--allow-empty", "-m", f"回放 {day}")
            fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
            fh.flush()


def _read(p: Path, default=None):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return {} if default is None else default


def main():
    args = sys.argv[1:]
    if args[:1] == ["--day"]:
        run_day(Path(args[1]), D.fromisoformat(args[2]))
        return 0
    if args[:1] == ["--worker"]:
        days = [D.fromisoformat(x) for x in Path(args[3]).read_text().split()]
        worker(Path(args[1]), days, Path(args[2]), days.pop(0))
        return 0

    def opt(name, default=None):
        if name in args:
            i = args.index(name)
            v = args[i + 1]
            del args[i:i + 2]
            return v
        return default
    jobs = min(2, int(opt("--jobs", 2)))   # 最多 2 组：这台电脑还在跑别的浏览器（12-09 开 14 组把无头浏览器挤崩、弹窗）
    out = Path(opt("--out", ROOT / "build" / "回放"))
    a, b = opt("--from"), opt("--to")
    keep = "--keep" in args
    args = [x for x in args if x != "--keep"]
    if args and not (a or b):   # 只回放这几天：每天单独一组，前面多跑一天当「昨天」
        work = [(x, [D.fromisoformat(x)]) for x in args]
    else:   # 一段日子每天都跑：切成几段连续的日子，每段在一个临时克隆里按顺序跑（复核闸、「上一版」都是前一天）
        a, b = D.fromisoformat(a or "2018-01-01"), D.fromisoformat(b or D.today().isoformat())
        ds = [a + _dt.timedelta(days=i) for i in range((b - a).days + 1)]
        n = min(len(ds), max(jobs, -(-len(ds) // 400)))
        work = [(f"{ds[j * len(ds) // n]}起", ds[j * len(ds) // n:(j + 1) * len(ds) // n]) for j in range(n)]
    os.nice(19 - os.nice(0))   # 最低优先级：这台电脑还有人在用，回放只用空闲的
    print(f"回放 {sum(len(ds) for _, ds in work)} 天，分 {len(work)} 组，{jobs} 组并行", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    (out / "days.jsonl").unlink(missing_ok=True)
    top = Path(tempfile.mkdtemp(prefix="看板回放-"))
    base = top / "base"
    subprocess.run(["git", "clone", "-q", "--local", str(ROOT), str(base)], check=True)
    shutil.copytree(ROOT / "data" / "raw", base / "data" / "raw")
    for sub in ("pipeline", "results"):   # 本目录里改了还没提交的程序一起带上，测的是现在这份
        shutil.copytree(ROOT / sub, base / sub, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    git(base, "add", "-A")
    git(base, "-c", "user.name=回放", "-c", "user.email=replay@local", "commit", "-q", "--allow-empty", "-m", "回放起点")
    src = json.loads((base / "data" / "sources.json").read_text())
    for r in src.values():   # 来源登记从头定基准（现在的校验截止日在回放日子之后）
        for k in ("历史校验截止", "历史校验值", "历史校验起点", "旧历史被改"):
            r.pop(k, None)
    (base / "data" / "sources.json").write_text(json.dumps(src, ensure_ascii=False, indent=1))
    git(base, "-c", "user.name=回放", "-c", "user.email=replay@local", "commit", "-q", "-am", "回放：来源登记重定基准")
    env = {**os.environ, "REPLAY_MEASURE": str(top / "量高")}
    procs, queue, t0 = [], list(enumerate(work)), time.monotonic()
    try:
        while queue or procs:
            while queue and len(procs) < jobs:
                i, (name, ds) = queue.pop(0)
                repo = top / f"g{i}"
                subprocess.run(["git", "clone", "-q", "--local", str(base), str(repo)], check=True)
                shutil.copytree(base / "data" / "raw", repo / "data" / "raw")
                (repo / "build").mkdir(exist_ok=True)
                warm = ds[0] - _dt.timedelta(days=1)
                (repo / "build" / "日子.txt").write_text("\n".join(x.isoformat() for x in [warm] + ds))
                f = top / f"g{i}.jsonl"
                p = subprocess.Popen([PY, "-I", str(repo / "pipeline" / "replay.py"), "--worker", str(repo), str(f),
                                      str(repo / "build" / "日子.txt")],
                                     env=env)
                procs.append((p, i, name, repo, f))
            for item in list(procs):
                p, i, name, repo, f = item
                if p.poll() is not None:
                    procs.remove(item)
                    with open(out / "days.jsonl", "a") as fh:
                        for line in (f.read_text().splitlines() if f.exists() else []):
                            fh.write(json.dumps({"组": name, **json.loads(line)}, ensure_ascii=False) + "\n")
                    if not keep:
                        shutil.rmtree(repo, ignore_errors=True)
                    print(f"  组 {name} 跑完（{time.monotonic() - t0:.0f} 秒）", flush=True)
            time.sleep(2)
    finally:
        for p, *_ in procs:
            p.kill()
        if not keep:
            shutil.rmtree(top, ignore_errors=True)
    summary = summarize(out / "days.jsonl")
    (out / "汇总.txt").write_text(summary)
    print(summary)
    print(f"总时长 {time.monotonic() - t0:.0f} 秒；明细 {out / 'days.jsonl'}")
    return 0


def summarize(path: Path) -> str:
    """按毛病归类：退出码、回到上一版的原因、验收不过、程序或数据的红橙（行情报警另列）、复核闸各类字段多久挂一次。"""
    from collections import Counter, defaultdict
    days = [json.loads(x) for x in path.read_text().splitlines()]
    real = [d for d in days if not d["暖身"]]
    lines = [f"回放 {len(real)} 天（另有 {len(days) - len(real)} 天暖身），每天平均 {sum(d['秒'] for d in real) / max(1, len(real)):.0f} 秒"]
    kinds = defaultdict(list)
    for d in real:
        if d["rc"] != 0:
            kinds[f"整次失败（退出码 {d['rc']}）：" + "；".join(m for p in d.get("验收", [])[-1:] for k, m in p if k is None)[:80]].append(d["日"])
        for k, why in (d.get("broken") or {}).items():
            kinds[f"回到上一版 {k}：{why}"].append(d["日"])
        for x in (d["状态"].get("数据问题") or []):
            kinds[f"数据问题 {x['名']}：{re.sub(r'停在 .*?，', '停在某天，', x['问题'])}"].append(d["日"])
        if d["状态"].get("第二来源核对通过") is False:
            kinds["第二来源核对不通过：" + "、".join(c[0] for c in d["核对"] if c[1] is False)].append(d["日"])
    lines.append("\n【程序或数据的毛病】（几天出事 · 举例）")
    for k, ds in sorted(kinds.items(), key=lambda x: -len(x[1])):
        lines.append(f"  {len(ds):4d} 天 · {ds[0]}… {k}")
    al = Counter(a["报警"] for d in real for a in (d["状态"].get("信号报警") or []))
    lines.append("\n【行情报警（正常）】" + "；".join(f"{k} {v} 天" for k, v in al.most_common()))
    pos = Counter()
    for d in real:
        for fig, p, _, _ in d.get("复核", []):
            pos[f"{fig} {re.sub(r'\[\d+\]', '[]', p)}"] += 1
    lines.append(f"\n【复核闸：和上一个回放日比会挂待复核的字段】（{len(real)} 天里几天）")
    for k, v in pos.most_common(60):
        lines.append(f"  {v:4d} · {k}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
