"""自测「坏一处不拖垮全部」（11-24 加）：在临时副本里故意弄坏一处，看整次更新是不是照样成功、只有坏的那个题目回到上一版。

用法：.venv/bin/python -I pipeline/selftest.py      （约 20 分钟；不碰本目录：每一项都在临时副本里跑）
每一项写「通过 / 不通过」，全部通过退出码 0。改了 run_all / render / acceptance / fetch / crosscheck 的出错处理，必须跑一遍。
全程断网跑（第二来源、XEN 连不上外面），结果不随外部网站好坏变；「云端」几项按云端的方式出图、写状态文件。
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / ".venv" / "bin" / "python")


def copy() -> Path:
    """临时副本：克隆本仓库（有提交历史，回到上一版靠它），再带上没进仓库的原始数据和本目录未提交的改动。"""
    top = Path(tempfile.mkdtemp(prefix="看板自测-"))
    TEMPS.append(top)
    d = top / "repo"
    subprocess.run(["git", "clone", "-q", "--local", str(ROOT), str(d)], check=True)
    shutil.copytree(ROOT / "data" / "raw", d / "data" / "raw")
    for sub in ("pipeline", "results"):   # 本目录里改了还没提交的程序一起带上，测的是现在这份
        shutil.copytree(ROOT / sub, d / sub, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(d), "-c", "user.name=自测", "-c", "user.email=selftest@local",
                    "commit", "-q", "-m", "自测起点", "--allow-empty"], check=True)
    return d


NET_OFF = {"HTTPS_PROXY": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9",
           "HTTP_PROXY": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9", "ALL_PROXY": "", "all_proxy": ""}
BOARDS = {"board0", "board1", "board2", "board3", "board4", "board5", "board6", "board7"}


def run(d: Path, env=None, cloud=False) -> tuple:
    e = {**os.environ, **NET_OFF, **(env or {})}
    e.pop("GITHUB_ACTIONS", None)
    if cloud:
        e["GITHUB_ACTIONS"] = "true"
    r = subprocess.run([PY, "-I", "pipeline/run_all.py", "--offline"], cwd=d, env=e, capture_output=True, text=True)
    broken = json.loads((d / "results" / "broken.json").read_text()) if (d / "results" / "broken.json").exists() else None
    return r.returncode, broken, r.stdout + r.stderr


def unchanged(d: Path, *paths: str) -> bool:
    return subprocess.run(["git", "-C", str(d), "diff", "--quiet", "HEAD", "--", *paths]).returncode == 0


def boards(broken) -> set:
    """回到上一版的周期题目（XEN、第二来源核对另算：断网时它们本来就取不到）"""
    return set(broken or {}) & BOARDS


def commit(d: Path, msg: str):
    subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(d), "-c", "user.name=自测", "-c", "user.email=selftest@local",
                    "commit", "-q", "-m", msg, "--allow-empty"], check=True)


def patch(d: Path, rel: str, old: str, new: str):
    f = d / rel
    s = f.read_text()
    assert s.count(old) == 1, f"{rel} 里找不到要改的地方：{old[:40]}"
    f.write_text(s.replace(old, new))


LONG_TIP = '''


_real_build = build


def build():   # 自测加的：照常算完，再把第一条悬停说明加长到超字数
    _real_build()
    import json as _j
    from pathlib import Path as _P
    f = _P(__file__).resolve().parent.parent / "results" / "board7.json"
    d = _j.loads(f.read_text())

    def first(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "依据" and isinstance(v, str):
                    x[k] = v + "自测故意加长" * 12
                    return True
                if first(v):
                    return True
        elif isinstance(x, list):
            return any(first(v) for v in x)
        return False
    assert first(d["显示"])
    f.write_text(_j.dumps(d, ensure_ascii=False, indent=1))
'''

RESULTS = []
TEMPS = []   # 每一项的临时副本（约 20 兆一份），跑完删掉


def case(name, ok, out=""):
    RESULTS.append((name, ok))
    print(("通过  " if ok else "不通过") + name)
    if not ok:
        print(out[-2500:])


def fred_tests():
    import datetime as dt
    import hashlib
    from unittest.mock import patch as mock

    import fetch

    today = dt.date.today()
    recent = today - dt.timedelta(days=1)
    old = today - dt.timedelta(days=100)
    series = {"gs10": fetch.SERIES["gs10"]}
    filename = series["gs10"]["file"]
    api = json.dumps({"count": 2, "observations": [
        {"date": old.isoformat(), "value": "."},
        {"date": recent.isoformat(), "value": "3.52"},
    ]}).encode()
    key = "mock-fred-key"
    with mock.dict(os.environ, {"FRED_API_KEY": key}), mock.object(fetch, "http_get", return_value=api):
        csv_data = fetch._download("gs10")
        case("FRED 官方 API 和旧 CSV 使用同一解析口径", fetch._parse_fred(csv_data) == [(recent, 3.52)])

    error = fetch.DownloadError("网站报错 403", f"https://example.org/?api_key={key}")
    with mock.object(fetch, "http_get", side_effect=error):
        try:
            fetch._fred_api("GS10", key)
        except fetch.DownloadError as exc:
            case("FRED API 请求失败时日志不会包含密钥", key not in str(exc) and exc.__suppress_context__)
        else:
            case("FRED API 请求失败时日志不会包含密钥", False)

    with mock.dict(os.environ, {"FRED_API_KEY": key}), \
            mock.object(fetch, "http_get", side_effect=[error, csv_data]) as get:
        case("FRED 官方 API 失败后可使用原 CSV", fetch._download("gs10") == csv_data and get.call_count == 2)
    with mock.object(fetch, "http_get", return_value=b'{"count":2,"observations":[{}]}'):
        try:
            fetch._fred_api("GS10", key)
        except fetch.DownloadError:
            case("FRED API 拒绝不完整的响应", True)
        else:
            case("FRED API 拒绝不完整的响应", False)

    with tempfile.TemporaryDirectory(prefix="fred-data-test-") as temp:
        raw = Path(temp)
        sources = raw / "sources.json"
        snapshot = raw / filename
        with mock.object(fetch, "RAW", raw), mock.object(fetch, "SOURCES", sources), mock.object(fetch, "SERIES", series):
            with mock.object(fetch, "_download", return_value=csv_data):
                original = fetch.fetch_all()["gs10"]
            with mock.object(fetch, "_download", side_effect=error), mock("builtins.print"):
                cached = fetch.fetch_all()["gs10"]
            case("FRED 下载失败时用上次发布的数据，保留数据日期和下载时间",
                 cached.get("沿用上次数据") and cached["下载时间"] == original["下载时间"]
                 and snapshot.read_bytes() == csv_data and str(recent) in fetch.problems({"gs10": cached})[0]["问题"])

            with mock.object(fetch, "_download", return_value=csv_data):
                recovered = fetch.fetch_all()["gs10"]
            case("FRED 恢复后清除告警", not recovered.get("这次失败"))

            stale = f"observation_date,GS10\n{old},3.52\n".encode()
            snapshot.write_bytes(stale)
            sources.write_text(json.dumps({"gs10": {**original, "末日": str(old),
                "文件校验值": hashlib.sha256(stale).hexdigest()}}))
            with mock.object(fetch, "_download", side_effect=error), mock("builtins.print"):
                expired = fetch.fetch_all()["gs10"]
            case("FRED 缓存超过数据公布周期时退回旧图", not snapshot.exists()
                 and expired.get("这次失败") and not expired.get("沿用上次数据"))


def main():
    sys.path.insert(0, str(ROOT / "pipeline"))
    fred_tests()
    # 1 正常（断网）：整次成功、没有题目出错；第二来源连不上＝「没核成」，不算「对不上」
    d = copy()
    rc, broken, out = run(d)
    cross = json.loads((d / "results" / "crosscheck.json").read_text())
    case("正常跑（断网）：整次成功、没有题目出错、第二来源连不上记「没核成」不记「对不上」",
         rc == 0 and boards(broken) == set() and any(c.get("没核成") for c in cross)
         and not any(c.get("通过") is False for c in cross), out)

    # 2 一个题目算不出（程序异常）：整次照样成功，只有它回到上一版
    d = copy()
    patch(d, "pipeline/board5.py", "def build():", "def build():\n    raise KeyError(24321)\n\n\ndef _build_off():")
    (d / "results" / "board5.json").write_text("{}")   # 先弄脏，看是不是真回到了上一版
    rc, broken, out = run(d)
    case("黄金算不出：整次成功、只有黄金回到上一版", rc == 0 and boards(broken) == {"board5"} and unchanged(d, "results/board5.json"), out)

    # 3 一条数据没下载到（网连不上）：用到它的题目回到上一版，别的照常；状态里写明这条数据这次没取到
    d = copy()
    (d / "data" / "raw" / "fred_DFII10.csv").unlink()
    rc, broken, out = run(d)
    src = json.loads((d / "data" / "sources.json").read_text())
    case("实际利率没下载到：整次成功、用到它的黄金回到上一版、来源登记写明这次失败",
         rc == 0 and "board5" in broken and "board1" not in broken and bool(src["dfii10"].get("这次失败")), out)

    # 4 出图出错（比如字多了超高）：只有它回到上一版
    d = copy()
    patch(d, "pipeline/render.py", '    data = json.loads((ROOT / "results" / f"{t[\'键\']}.json").read_text())["显示"]',
          '    data = json.loads((ROOT / "results" / f"{t[\'键\']}.json").read_text())["显示"]\n'
          '    if t["键"] == "board7":\n        raise RuntimeError("自测：图高超出范围")')
    rc, broken, out = run(d)
    case("金融状况出图出错：整次成功、只有金融状况回到上一版", rc == 0 and boards(broken) == {"board7"}, out)

    # 5 某个题目自己的验收不过：只有它回到上一版
    d = copy()
    patch(d, "pipeline/acceptance.py", "    with part(None):\n        check_disclosure()",
          "    with part('board6'):\n        check(False, '自测：故意不过')\n    with part(None):\n        check_disclosure()")
    rc, broken, out = run(d)
    case("原油验收不过：整次成功、只有原油回到上一版", rc == 0 and boards(broken) == {"board6"} and unchanged(d, "results/board6.json"), out)

    # 5b 数一变、某条悬停说明超字数（会随数据变的检查，11-24 前是全看板共用的）：只有它回到上一版
    d = copy()
    with open(d / "pipeline" / "board7.py", "a") as fh:
        fh.write(LONG_TIP)
    rc, broken, out = run(d)
    case("金融状况悬停说明超字数：整次成功、只有金融状况回到上一版",
         rc == 0 and boards(broken) == {"board7"} and broken["board7"].startswith("验收不过")
         and unchanged(d, "results/board7.json"), out)

    # 5c 共用检查里查到某个题目时程序出错（11-25 前算全看板的，整次失败）：只算那个题目
    d = copy()
    patch(d, "pipeline/acceptance.py", '        CUR[0] = t["键"]\n        d = json.loads(',
          '        CUR[0] = t["键"]\n        if t["键"] == "board6":\n            raise KeyError("自测")\n        d = json.loads(')
    rc, broken, out = run(d)
    case("共用检查里查原油时程序出错：整次成功、只有原油回到上一版", rc == 0 and boards(broken) == {"board6"}, out)

    # 5d 某个题目的结果缺页（验收一读就出错，11-25 前整次验收崩掉）：验收只记在它头上
    d = copy()
    subprocess.run([PY, "-I", "pipeline/run_all.py", "--offline"], cwd=d, env={**os.environ, **NET_OFF}, capture_output=True)
    f6 = d / "results" / "board6.json"
    j6 = json.loads(f6.read_text())
    del j6["显示"]["历次"]
    f6.write_text(json.dumps(j6, ensure_ascii=False))
    r = subprocess.run([PY, "-I", "-c", "import sys,json; sys.path.insert(0,'pipeline'); import acceptance; "
                        "print(json.dumps(acceptance.run(), ensure_ascii=False))"], cwd=d, capture_output=True, text=True)
    try:
        fails = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        fails = None
    case("原油结果缺页：验收不崩、只记在原油头上", bool(fails) and {k for k, _ in fails} == {"board6"}, r.stdout + r.stderr)

    # 6 全看板共用的检查不过：整次失败（不发布）
    d = copy()
    patch(d, "pipeline/acceptance.py", "    with part(None):\n        check_disclosure()",
          "    with part(None):\n        check(False, '自测：共用检查不过')\n    with part(None):\n        check_disclosure()")
    rc, broken, out = run(d)
    case("共用检查不过：整次失败（而且是因为这条检查，不是程序崩了）", rc == 1 and "自测：共用检查不过" in out, out)

    # 7 官方缺一个月（11-24 真事：一年前那个月物价没公布）：景气页照样算出阶段，不崩
    d = copy()
    f = d / "data" / "raw" / "fred_CPIAUCSL.csv"
    rows = f.read_text().splitlines()
    k = max(i for i, r in enumerate(rows) if r[:4].isdigit() and r.split(",")[1])
    rows[k - 12] = rows[k - 12].split(",")[0] + ","   # 最新一个月往前 12 个月挖空
    f.write_text("\n".join(rows) + "\n")
    rc, broken, out = run(d)
    case("物价缺一个月：整次成功、景气页没出错", rc == 0 and "board3" not in (broken or {}), out)

    # 7b 改了旧历史的判断（11-25 真事：标普日收盘只给最近 10 年，窗口一挪就被当成改了旧历史）
    d = copy()

    def fetch_off():
        subprocess.run([PY, "-I", "-c", "import sys; sys.path.insert(0, 'pipeline'); import fetch; fetch.fetch_all(offline=True)"],
                       cwd=d, check=True, capture_output=True)
        return json.loads((d / "data" / "sources.json").read_text())
    fetch_off()   # 先用本机已有的原始数据定一次基准
    f = d / "data" / "raw" / "fred_SP500.csv"
    rows = f.read_text().splitlines()
    f.write_text("\n".join(rows[:1] + rows[6:]) + "\n")   # 窗口往前挪：最早 5 天掉出去
    g = d / "data" / "raw" / "fred_GS10.csv"
    rows = g.read_text().splitlines()
    day, val = rows[5].split(",")
    rows[5] = f"{day},{float(val) + 1:.2f}"   # 1953 年的旧值被改
    g.write_text("\n".join(rows) + "\n")
    src = fetch_off()
    src2 = fetch_off()   # 下一班：报警不能自己消失（11-25 前只亮一班）
    subprocess.run([PY, "-I", "pipeline/fetch.py", "--ack"], cwd=d, check=True, capture_output=True)
    src3 = fetch_off()   # 有人核过：以现在的数据为新基准
    src4 = fetch_off()
    flags = [x["gs10"].get("旧历史被改") for x in (src, src2, src3, src4)]
    case("旧历史：标普窗口往前挪不报；长期利率改了旧值要报，下一班照样报，核过后不再报",
         src["sp500_daily"]["旧历史被改"] is not True and flags[:2] == [True, True] and flags[2] is not True
         and flags[3] is False, json.dumps({"标普": src["sp500_daily"].get("旧历史被改"), "长期利率四班": flags}, ensure_ascii=False))

    # 7c 下载限时：一个网站接上了却不回话（11-25 审查查出：原来能拖过云端时限，整班被掐、全部不更新）
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(50)   # 只接不答
    port = srv.getsockname()[1]
    code = ("import sys,time,json; sys.path.insert(0,'pipeline'); import fetch\n"
            "fetch.TIMEOUT, fetch.PER_TRY, fetch.BUDGET = 1, 2, 60\n"
            "t=time.monotonic(); why=[]\n"
            f"for i in range(6):\n"
            f"    try: fetch.http_get('http://127.0.0.1:{port}/x%d' % i)\n"
            "    except fetch.DownloadError as e: why.append(e.reason)\n"
            "a=time.monotonic()-t\n"
            "fetch.BUDGET=a+3\n"
            "try: fetch.http_get('http://localhost:9/y')\n"
            "except fetch.DownloadError as e: why.append(e.reason)\n"
            "print(json.dumps({'秒':round(a,1),'原因':why}, ensure_ascii=False))")
    r = subprocess.run([PY, "-I", "-c", code], cwd=ROOT, capture_output=True, text=True, env={**os.environ, "NO_PROXY": "*", "no_proxy": "*"})
    srv.close()
    try:
        got = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        got = {}
    why = got.get("原因", [])
    case("下载限时：网站不回话，连着两条失败就跳过这个网站，总时间超了剩下的跳过",
         len(why) == 7 and why[0] == "网站超时" and why[2:6] == ["网站连不上，这次跳过"] * 4 and got.get("秒", 99) < 25
         and why[6] in ("下载总时间超了，这次跳过", "网站连不上"), r.stdout + r.stderr)

    # 8 云端：浏览器没了（所有题目都出不了图）：整次照样跑完、看板上的图一张没动、出图记账没动、状态文件逐个写明
    d = copy()
    patch(d, "pipeline/render.py", "def chrome():", 'def chrome():\n    raise RuntimeError("找不到浏览器，没法出图")\n\n\ndef _chrome_off():')
    rc, broken, out = run(d, cloud=True)
    st = json.loads((d / "看板" / "状态.json").read_text())
    case("云端浏览器没了：整次跑完、图一张没动、状态文件写明每个题目没更新",
         rc == 0 and boards(broken) == BOARDS and unchanged(d, "看板/黄金", "看板/00 共振总表.png", "results/render_hash.json")
         and len(st.get("出错", [])) >= len(BOARDS), out)

    # 9 云端：原油第二张图出不了（第一张已出过）：原油的图和出图记账都回到上一版；断网时第二来源「没核成」只进数据问题、不报红；
    #   上一班记的「云端失败」被这一班成功冲掉
    d = copy()
    hf = d / "results" / "render_hash.json"
    h = json.loads(hf.read_text())
    for k in [k for k in h if k.startswith("原油/")]:
        h[k] = "自测旧值"   # 上一版记账和现在内容不一样，第一张图一定会重出
    hf.write_text(json.dumps(h, ensure_ascii=False, indent=1))
    subprocess.run([PY, "-I", "pipeline/mark_failed.py", "自测"], cwd=d, check=True, capture_output=True)
    commit(d, "自测：上一版")
    patch(d, "pipeline/render.py", "def shoot(html_text, h, out_png: Path):",
          'def shoot(html_text, h, out_png: Path):\n    if out_png.name.startswith("02 历次"):\n        raise RuntimeError("自测：第二张图出不了")\n    _shoot(html_text, h, out_png)\n\n\ndef _shoot(html_text, h, out_png: Path):')
    rc, broken, out = run(d, cloud=True)
    st = json.loads((d / "看板" / "状态.json").read_text())
    h2 = json.loads(hf.read_text())
    case("云端原油第二张图出不了：原油的图和出图记账回到上一版，第二来源没核成不报红，上一班的云端失败消掉",
         rc == 0 and boards(broken) == {"board6"} and unchanged(d, "看板/原油")
         and all(v == "自测旧值" for k, v in h2.items() if k.startswith("原油/")) and any(k.startswith("原油/") for k in h2)
         and st.get("第二来源核对通过") is True and any("没核成" in x["问题"] for x in st.get("数据问题", []))
         and "云端失败" not in st and [x["题目"] for x in st.get("出错", []) if x["题目"] in ("原油",)] == ["原油"], out)

    # 10 云端那一班没跑成：状态文件记一笔、连着失败累计次数、别的内容不丢
    d = copy()
    before = json.loads((d / "看板" / "状态.json").read_text())
    for _ in range(2):
        subprocess.run([PY, "-I", "pipeline/mark_failed.py", "计算、出图、验收"], cwd=d, check=True, capture_output=True)
    after = json.loads((d / "看板" / "状态.json").read_text())
    case("云端没跑成记一笔：次数累计、原来的内容不丢",
         after.get("云端失败", {}).get("次数") == 2 and after["云端失败"]["环节"] == "计算、出图、验收"
         and {k: v for k, v in after.items() if k != "云端失败"} == {k: v for k, v in before.items() if k != "云端失败"})

    # 8 菜单提示的拼法：数据停太久、这次没取到，按每条数据自己的节奏
    import datetime as dt
    import fetch
    reg = {k: {"末日": "2026-11-19"} for k in fetch.SERIES}
    reg["nasdaq"]["这次失败"] = "网站连不上"
    probs = fetch.problems(reg, dt.date(2026, 11, 23))   # 周一：实际利率停在上周四，4 天，没超 7 天，不该报
    names = {p["名"] for p in probs}
    case("数据问题：周末晚贴的不报，没取到的报", "实际利率" not in names and any("这次没取到" in p["问题"] for p in probs))
    probs = fetch.problems(reg, dt.date(2026, 12, 1))
    case("数据问题：每天更新的停了 12 天要报", any(p["名"] == "实际利率" for p in probs))

    # 9 第二来源核对标普（12-01 加）：席勒表最新一个月是单日收盘价，跟整月均价差几个百分点也不报；更早的月份真对不上照样报
    import crosscheck
    full = {(2026, 8): 6900.0, (2026, 9): 7000.0, (2026, 10): 7200.0, (2026, 11): 7300.0}

    def fake(oct_, nov):
        sh = {**full, (2026, 10): oct_, (2026, 11): nov}
        return lambda key: ([(dt.date(y, m, 1), v) for (y, m), v in sh.items()] if key == "sp500_monthly"
                            else [(dt.date(y, m, x), v) for (y, m), v in full.items() for x in range(1, 21)])
    crosscheck.parse = fake(7200.0, 7300.0 * 1.031)
    r = crosscheck.check_sp()
    case("标普核对：席勒最新一个月是单日价，差 3% 不报", r["通过"] is True and "2026-11" not in r["明细"], json.dumps(r, ensure_ascii=False))
    crosscheck.parse = fake(7200.0 * 1.02, 7300.0)
    r = crosscheck.check_sp()
    case("标普核对：更早的整月对不上 2% 要报", r["通过"] is False, json.dumps(r, ensure_ascii=False))

    # 10 日期上的坎（2026-12-09 日期预演查出，每条一正一反）
    import importlib
    import acceptance
    import board0
    import board1
    import defs as K
    crosscheck = importlib.reload(crosscheck)

    def on(day):
        """假的「今天」：只换模块里 dt.date.today()，别的照旧。"""
        class FD(dt.date):
            @classmethod
            def today(cls):
                return cls(day.year, day.month, day.day)
        return type("dt", (), {"date": FD, "timedelta": dt.timedelta, "datetime": dt.datetime, "timezone": dt.timezone})

    # 10a 四年周期样本数：按「数据截至」和每条数据自己有没有年底的数，不按机器日历
    def ser(rows, monthly):
        return board1.Series(rows, monthly=monthly)
    sp_dec = ser([(dt.date(y, m, 1), 1.0) for y in range(2000, 2027) for m in range(1, 13)], True)   # 席勒表还没贴 1 月
    sp_jan = ser([(dt.date(y, m, 1), 1.0) for y in range(2000, 2027) for m in range(1, 13)] + [(dt.date(2027, 1, 1), 1.0)], True)
    case("样本数：元旦后席勒表还没贴 1 月，不要求去年一整年（原来连着几天退回四年周期）",
         acceptance.want_years(sp_dec, dt.date(2027, 1, 4))[-1] == 2025)
    case("样本数：1 月数一贴出来，去年这一年就要算进来，漏了照样拦",
         acceptance.want_years(sp_jan, dt.date(2027, 1, 20))[-1] == 2026
         and acceptance.want_years(ser([(dt.date(2015, 1, 1) + dt.timedelta(days=i), 1.0) for i in range(4383)], False),
                                   dt.date(2027, 1, 1))[-1] == 2026)

    # 10b 财政部当年存档：1 月上半月 404 只用去年的；别的月份、别的错照样报没核成
    def tre(err):
        def f(y, cols=("10 Yr", "3 Mo")):
            if y == 2027:
                raise fetch.DownloadError(err, "par-yield-curve-rates-2027.csv")
            return {c: {dt.date(2026, 12, 30): 4.0} for c in cols}
        return f

    def try_tre(day, err):
        crosscheck._TRE.clear()
        crosscheck.dt, crosscheck.treasury_rates = on(day), tre(err)
        try:
            return crosscheck._treasury()
        except fetch.DownloadError:
            return None
    case("财政部：元旦后当年存档还没有（404），只用去年的，不报没核成", bool(try_tre(dt.date(2027, 1, 2), "网站报错 404")))
    case("财政部：3 月当年存档 404、1 月连不上，照样报没核成",
         try_tre(dt.date(2027, 3, 2), "网站报错 404") is None and try_tre(dt.date(2027, 1, 2), "网站连不上") is None)

    # 10c 币价年末核对：币量还没贴 12 月 31 日就先不核；中间真缺的年末照样报
    def cm(skip=None, last=dt.date(2026, 12, 30)):
        days_ = [dt.date(2024, 12, 1) + dt.timedelta(days=i) for i in range((last - dt.date(2024, 12, 1)).days + 1)]
        return lambda key, *a: [(x, 100.0) for x in days_ if x != skip]
    crosscheck.dt, crosscheck.coinbase_close = on(dt.date(2027, 1, 1)), (lambda p, d: 100.0)
    crosscheck.parse = cm()
    r = crosscheck.check_crypto("btc", "BTC-USD", 2025)
    case("币价年末：元旦币量还没贴 12 月 31 日，先不核、不报红", r["通过"] is True and "2026" not in r["明细"], json.dumps(r, ensure_ascii=False))
    crosscheck.parse = cm(skip=dt.date(2025, 12, 31))
    r = crosscheck.check_crypto("btc", "BTC-USD", 2025)
    case("币价年末：中间的年末真缺了照样报", r["通过"] is False and r["明细"].get("2025") == "缺数据", json.dumps(r, ensure_ascii=False))

    # 10d 图上的百分数和明细：两次四舍五入（0.33496 写 33%、存 0.335）不算对不上；真差一个点照样拦
    case("百分数：0.335 图上写 33% 或 34% 都认", acceptance.same_pct("33%", 0.335) and acceptance.same_pct("34%", 0.335))
    case("百分数：真对不上（0.335 写成 35%、32%）照样拦", not acceptance.same_pct("35%", 0.335) and not acceptance.same_pct("32%", 0.335))

    # 10e 规律表悬停说明：变成「有点用」多出理由放不下，就换短说法；主句本身超了不替它截断（验收拦）
    why50 = "长" * 50
    t1 = K.tip(why50, "。换算法有一种不过，只算有点用")
    case("悬停说明：变成有点用、理由放不下，自动换短说法", len(t1) <= K.TIP_MAX and t1.endswith("只算有点用"), t1)
    case("悬停说明：主句自己就超字数，不偷偷截断（留给验收拦）", len(K.tip("长" * 61, "。成立不到 80%，只算有点用")) > K.TIP_MAX)

    # 10f 共振总表的「明年」跟四年周期那页的日子走：元旦白天比特币还停在 12 月 31 日，就还是 27 年
    real_load, real_out = board0.load, board0.OUT

    def b0(asof):
        board0.load = lambda k: dict(real_load(k), 数据截至=asof) if k == "board1" else real_load(k)
        board0.OUT = Path(tempfile.mkdtemp(prefix="看板自测-")) / "board0.json"
        TEMPS.append(board0.OUT.parent)
        board0.dt = on(dt.date(2027, 1, 1))
        try:
            return json.dumps(board0.build(), ensure_ascii=False)
        finally:
            board0.load, board0.OUT, board0.dt = real_load, real_out, dt
    a, b = b0("2026-12-31"), b0("2027-01-01")
    case("总表明年：元旦白天四年周期还在 26 年，总表也说 27 年", "27年" in a and "28年" not in a)
    case("总表明年：四年周期到了 27 年，总表跟着说 28 年", "28年" in b and "27年标普" not in b)

    # 复核闸：还在进行的那一轮（"完": False）只比说法不比数字（12-09 比特币一路创新低，同一处天天挂待复核）
    import review as R

    def same(a, b):
        return dict(R.flatten(a, mask=True)) == dict(R.flatten(b, mask=True))
    row = {"名": "25年顶（这轮）", "最深": "-53%", "完": False, "见底": "未确认",
           "依据": "见顶 25年10月6日 12.5万，最低 26年6月30日 5.9万；再高过顶才算见底"}
    newlow = dict(row, 最深="-66%", 依据="见顶 25年10月6日 12.5万，最低 26年12月5日 4.3万；再高过顶才算见底")
    case("复核闸：这一轮又创新低、只是数字变了，不挂待复核", same({"节奏": {"轮": [row]}}, {"节奏": {"轮": [newlow]}}))
    case("复核闸：这一轮见底确认照样要认可", not same({"节奏": {"轮": [row]}}, {"节奏": {"轮": [dict(newlow, 完=True, 见底="420 天")]}}))
    case("复核闸：这一轮说法变了照样要认可", not same({"节奏": {"轮": [row]}}, {"节奏": {"轮": [dict(row, 依据="见顶 25年10月6日 12.5万，见底 26年6月30日 5.9万")]}}))
    case("复核闸：已结束的轮次数字变了照样要认可", not same({"节奏": {"轮": [dict(row, 完=True)]}}, {"节奏": {"轮": [dict(row, 完=True, 最深="-66%")]}}))
    case("复核闸：新数据让样本数和比例差 1（121/167→122/168、72%→73%），算微动、不挂待复核",
         R.small("1 年后更高：标普121/167，平时 74%", "1 年后更高：标普122/168，平时 74%") and R.small("72%", "73%"))
    case("复核闸：比例差 2 个点、判断词变了、小数差得多，照样要认可",
         not R.small("72%", "74%") and not R.small("有用", "有点用") and not R.small("1.03 倍", "1.90 倍")
         and not R.small("比平时高 3 点", "比平时低 3 点"))
    cols = [{"年": 2026, "结论": "最弱", "色": "跌", "今年": True}, {"年": 2027, "结论": "开年涨", "色": "涨", "今年": False}]
    flip = [dict(cols[0], 今年=False), dict(cols[1], 今年=True)]
    case("复核闸：元旦「今年」换到下一列、结论没变，不挂待复核", same({"总表": {"列": cols}}, {"总表": {"列": flip}}))
    case("复核闸：换年的同时结论、颜色或年份变了，照样要认可",
         all(not same({"总表": {"列": cols}}, {"总表": {"列": [flip[0], dict(flip[1], **x)]}})
             for x in ({"结论": "不稳"}, {"色": "跌"}, {"年": 2028})))
    case("复核闸：记进改动记录的是原样数字，不是遮掉的", dict(R.flatten(newlow))["/最深"] == "-66%")

    # 11 历史回放查出的（12-09，pipeline/replay.py 把「今天」拨回 2018–2026 每一天跑；每条一正一反）
    import board2

    # 11a 图二：加息当月的十年期月均要到下月初才公布，这几天照样算；中间真缺月照样出错
    def rate_ok(drop):
        S_ = board2.Study(dt.date.today())
        S_.gs = {m: v for m, v in S_.gs.items() if not drop(m)}
        try:
            board2.stats_for(S_, *K.RATE_VARIANTS[0])
            return True
        except KeyError:
            return False
    hs2 = [board2.ym(e["日期"]) for e in board2.stats_for(board2.Study(dt.date.today()), *K.RATE_VARIANTS[0])["事件"] if e["类"] == "H"]
    case("图二：加息当月十年期月均还没出（加息第二天到月底），照样算、不整页出错", rate_ok(lambda m: m >= hs2[-1]))
    case("图二：中间缺了某次加息那个月的月均（后面的月都有），照样出错", not rate_ok(lambda m: m == hs2[-2]))

    # 11b 图五：第一次降息要满 1 年、进了统计期（上一年 12 月）才算，跟图二比的是这一批
    ev5 = {"明细": {"事件": [{"日期": "2019-08-01", "类": "C"}, {"日期": "2022-03-17", "类": "H"}, {"日期": "2024-09-19", "类": "C"}]}}
    got = [x["日期"] for x in acceptance.full_year_cuts(ev5, "2025-12-31")]
    case("图五：新一轮降息还没满 1 年（24-09 降息、25 年底），不算跟图二对不上", got == ["2019-08-01"], str(got))
    got = [x["日期"] for x in acceptance.full_year_cuts(ev5, "2026-01-05")]
    case("图五：满 1 年进了统计期就要算进来，漏了照样拦", got == ["2019-08-01", "2024-09-19"], str(got))

    # 11c 四年周期格子的悬停说明：例外年份加「最多 / 最少」放不下就不列例外年份；放得下照样列
    w = board1.year_why("纳指", 2, 7, 11, K.direction_label(7, 11), ["1974", "1978", "1990", "1994"], "；涨的次数和涨幅都是四种年份里最少")
    case("四年周期：4 个例外年份加「最少」超 60 字，不列例外年份（18 年底原来整页退回）",
         len(w) <= K.TIP_MAX and "例外" not in w and w.endswith("最少"), w)
    w = board1.year_why("纳指", 3, 11, 13, K.direction_label(11, 13), ["1987", "2011"], "；涨的次数和涨幅都是四种年份里最多")
    case("四年周期：放得下照样列例外年份", "例外是 1987、2011 年" in w and len(w) <= K.TIP_MAX, w)

    # 11d 下次减半：高度按减半表有几个算（减半表退到 23 年底只有 3 次，推算的是 24 年 4 月那次）；减半日抄错自检照样报
    blk = board1.Series([r for r in fetch.parse("btc", "BlkCnt") if r[0] < dt.date(2024, 1, 1)])
    real_h = K.HALVINGS
    try:
        K.HALVINGS = real_h[:3]
        nh = board1.next_halving(blk)
        K.HALVINGS = real_h[:2] + [dt.date(2020, 6, 30)]
        nh_bad = board1.next_halving(blk)
    finally:
        K.HALVINGS = real_h
    case("下次减半：减半表少一次（当作 23 年底），推算的还是下一次减半、误差 1 个月内",
         abs((dt.date.fromisoformat(nh["估计日"]) - dt.date(2024, 4, 20)).days) <= 30 and abs(nh["回推2020减半误差块数"]) <= 300,
         json.dumps(nh, ensure_ascii=False))
    case("下次减半：减半日抄错，自检照样报误差过大", abs(nh_bad["回推2020减半误差块数"]) > 300, json.dumps(nh_bad, ensure_ascii=False))

    # 11f 政策利率核对：实际成交利率偶尔出界一个工作日不报红；连着几天出界照样报
    crosscheck = importlib.reload(crosscheck)

    def policy(out_days):
        ds = [dt.date(2026, 6, 1) + dt.timedelta(days=i) for i in range(200)]
        crosscheck.parse = lambda key: ([(d, 2.0) for d in ds] if key == "target_lo" else [(d, 2.25) for d in ds] if key == "target_hi"
                                        else [(d, 2.30 if d in out_days else 2.10) for d in ds])
        return crosscheck.check_policy()
    r = policy({dt.date(2026, 12, 8)})
    case("政策利率核对：资金面抽紧出界一个工作日（如 2019-09-17），不报红", r["通过"] is True, json.dumps(r, ensure_ascii=False))
    r = policy({dt.date(2026, 12, 8), dt.date(2026, 12, 9), dt.date(2026, 12, 10)})
    case("政策利率核对：连着几个工作日出界照样报", r["通过"] is False, json.dumps(r, ensure_ascii=False))

    # 11e 报警开关：图上的数四舍五入后正好压线，开着关着都认；离线远一点照样拦
    le1 = (lambda v: v <= 1.0)
    case("报警开关：正好压线（1.003 写 1.00、没报警）不算对不上",
         acceptance.alarm_ok(False, 1.0, 1.0, le1) and acceptance.alarm_ok(True, 1.0, 1.0, le1))
    case("报警开关：离线一格（0.99 没报警、1.01 报了警）照样拦",
         not acceptance.alarm_ok(False, 0.99, 1.0, le1) and not acceptance.alarm_ok(True, 1.01, 1.0, le1))

    # 12 XEN：连着几班没取到要数对（菜单满 2 班才亮橙色），成功一班归零
    import xen
    r = {"显示": {"失败": None}, "明细": {}}
    seen = []
    for _ in range(2):
        xen.mark_failed(r, ValueError("自检不过：本次曲线不是日级"), dt.date(2026, 12, 14))
        seen.append(r["显示"]["连续失败"])
    case("XEN：第一班没取到记 1、第二班记 2，原因照写", seen == [1, 2] and r["显示"]["失败"] == "新算出的表没过自检", str(r))
    r = {"显示": {"失败": None}, "明细": {}}   # 成功那班整段重新出表，不带「连续失败」
    xen.mark_failed(r, ValueError("网络请求失败"), dt.date(2026, 12, 15))
    case("XEN：中间成功过一班，再失败从 1 数起", r["显示"]["连续失败"] == 1, str(r))

    bad = [n for n, ok in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(bad)}/{len(RESULTS)} 项通过" + (f"；不通过：{'、'.join(bad)}" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    try:
        code = main()
    finally:
        for t in TEMPS:
            shutil.rmtree(t, ignore_errors=True)
    sys.exit(code)
