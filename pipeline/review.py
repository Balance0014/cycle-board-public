"""复核闸：每个题目看板上显示的内容，和它的「已认可版」逐条对比。

- 有变动 → 看板右上角挂「待复核」，菜单栏变橙；不会自己悄悄改掉结论。
- 复核通过后运行：python pipeline/review.py --approve "一句话标题（40 字内）" "细节 1" "细节 2" …
  把所有题目的当前显示存成新的已认可版，并在「改动记录.md」最上面追加一条（菜单栏「改动记录」里能看到）。不写说明不让认可。
"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from topics import TOPICS  # noqa: E402
NAME = {t["键"]: t["名"] for t in TOPICS}

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
OUT = RES / "review.json"
LOG = ROOT / "改动记录.md"
# 不算结论变动的：每天都会变的日期；时间线色块的位置（只是画图用的比例，日期本身在「字」里，变了照样会查出来）；
# 「现在」「信号」是每天跟着数据走的实时状态，不是结论，不用认可（信号报警另有菜单栏提醒）
IGNORE = {"数据截至", "最新数据", "起", "止", "现在", "信号", "对现在", "总表句", "今年"}   # 「对现在」由已认可的结论加实时报警拼成，跟着日子走；「最新数据」是菜单里写的数据日期
# 「总表句」＝现在处在哪个阶段（共振总表顶上那行），每月跟着数据变，和「现在」一样是实时状态；不放进来，每次换阶段或缺月
# 都会挂「待复核」，没人维护时菜单就一直橙（11-24 查出）。历史统计、判断词照样要认可
# 「今年」＝四年周期表头上标哪一列是今年（只有是、不是），跟着日历走：元旦那天换到下一列，结论一个字没变却挂了 2 处
# 「待复核」、菜单橙色叹号（2027-01-02 查出）。每一列的年份、结论、依据照样要认可
SHOWN = {"字", "数", "结论", "名", "标题", "周期", "之后", "平时", "判断"}   # 写进改动记录的字段（颜色、开关这类跟着字变，不重复记）
# 还在进行的那一轮（带 "完": False 的一格：比特币这轮、黄金这轮、四年周期还没确认的大底）里的价位、日期、跌幅
# 每创一次新低就变，是跟着行情走的实时数（币价有 Coinbase 第二来源核对），只比说法不比数字；
# 这一轮结束（"完" 变 True、「未确认」变天数）或说法变了照样要认可（12-09 比特币一路创新低、同一处挂了 5 天查出）
LIVE_NUM = re.compile(r"\d[\d,.]*")
# 新数据进来、官方修订旧数，历史统计里的样本数和比例会差 1（如「121/167」变「122/168」、「72%」变「73%」）：
# 说法和判断词一个字没变，只是数字微动，不挂待复核，自动存成新的已认可版并在改动记录里记一行。
# 12-22 景气页 22 处全是这种 ±1、挂了橙色叹号；之前回放里复核闸挂的大多也是这种。判断词、颜色、说法变了照样要人认可。
def small(a, b) -> bool:
    if not (isinstance(a, str) and isinstance(b, str)) or a == b or LIVE_NUM.sub("#", a) != LIVE_NUM.sub("#", b):
        return False
    for x, y in zip(LIVE_NUM.findall(a), LIVE_NUM.findall(b)):
        x, y = float(x.replace(",", "")), float(y.replace(",", ""))
        if abs(x - y) > max(1.0 if float(x).is_integer() and float(y).is_integer() else 0.0, 0.01 * max(abs(x), abs(y))) + 1e-9:
            return False
    return True


def cur_path(t):
    return RES / f"{t['键']}.json"


def approved_path(t):
    return RES / "approved" / f"{t['键']}.json"


def flatten(x, path="", mask=False, live=False):
    if isinstance(x, dict):
        live = live or x.get("完") is False
        for k, v in x.items():
            # 第一层是整页（黄金、原油的第一页也叫「现在」）：整页不能被当成「现在」那行跳过，
            # 不然金价历次大跌那张表改了没人管（11-19 查出来补的）
            if k not in IGNORE or (path == "" and isinstance(v, dict) and "标题" in v):
                yield from flatten(v, f"{path}/{k}", mask, live)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from flatten(v, f"{path}[{i}]", mask, live)
    else:
        yield path, (LIVE_NUM.sub("#", x) if mask and live and isinstance(x, str) else x)


def diff(absorb=True):
    changes, drift = [], []
    for t in TOPICS:
        if t.get("置顶") or not cur_path(t).exists():   # 置顶项目不走复核闸（见 xen.py 开头）
            continue
        if not t["目录"]:   # 共振总表全由各题目已认可的结论加实时信号拼成，不单独复核（各题目的结论变了在各自那里拦）
            continue
        if not approved_path(t).exists():
            changes.append({"图": t["名"], "位置": "全部", "原来": None, "现在": "首次生成，尚未认可"})
            continue
        try:
            cd, od = json.loads(cur_path(t).read_text())["显示"], json.loads(approved_path(t).read_text())
            cur, old = dict(flatten(cd)), dict(flatten(od))                       # 写进记录的原样
            cm, om = dict(flatten(cd, mask=True)), dict(flatten(od, mask=True))   # 对比用的：进行中那一轮只比说法
        except (OSError, ValueError, KeyError, TypeError) as e:   # 一个题目对比不了：当作有变动、要人看，不拖垮别的题目
            changes.append({"图": t["名"], "位置": "全部", "原来": None, "现在": f"对比不了：{type(e).__name__}"})
            continue
        moved = [k for k in sorted(set(cur) | set(old)) if om.get(k) != cm.get(k)]
        real = [k for k in moved if not small(om.get(k), cm.get(k))]
        changes += [{"图": t["名"], "位置": k, "原来": old.get(k), "现在": cur.get(k)} for k in real]
        if moved and not real and absorb:   # 只有数字微动：自动认可（见 small）
            approved_path(t).write_text(json.dumps(cd, ensure_ascii=False, indent=1))
            drift.append(f"{t['名']} {len(moved)} 处")
    if drift:
        title = f"## {(dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=8)).date().isoformat()} · 新数据让历史统计小幅变动（自动，结论没变）"
        head, _, rest = LOG.read_text().partition("\n## ") if LOG.exists() else ("# 看板改动记录\n", "", "")
        line = f"- 样本数或比例差 1：{'、'.join(drift)}；判断词和说法都没变"
        LOG.write_text(head.rstrip() + "\n\n" + title + "\n" + line + ("\n\n## " + rest if rest else "\n"))
    OUT.write_text(json.dumps({"待复核数": len(changes), "变动": changes}, ensure_ascii=False, indent=1))
    return changes


def where(topic, path, disp):
    """把对比路径翻成人话，例如 四年周期 /总表/行[0]/格子[1]/字 → 四年周期 标普 2027年。认不出的照原样写。"""
    try:
        if topic == NAME["board1"]:
            if m := re.match(r"/总表/行\[(\d+)\]/格子\[(\d+)\]", path):
                r, c = map(int, m.groups())
                return f"{topic} {disp['总表']['行'][r]['名称']} {disp['总表']['列'][c]['年']}年"
            if m := re.match(r"/总表/列\[(\d+)\]", path):
                return f"{topic} {disp['总表']['列'][int(m[1])]['年']}年表头"
            if m := re.match(r"/明年/行\[(\d+)\]/格子\[(\d+)\]", path):
                r, q = map(int, m.groups())
                return f"{topic} {disp['明年']['标题']} {disp['明年']['行'][r]['名称']} {q + 1}季度"
            if m := re.match(r"/总表/行\[(\d+)\]", path):
                return f"{topic} {disp['总表']['行'][int(m[1])]['名称']}"
            if m := re.match(r"/明年/行\[(\d+)\]", path):
                return f"{topic} {disp['明年']['标题']} {disp['明年']['行'][int(m[1])]['名称']}"
            for key, name in (("/总表/时间线", "时间线"), ("/总表/失效条件", "失效条件"), ("/总表/怎么读", "怎么读"),
                              ("/明年/低点", "明年 低点"), ("/明年/风险", "明年 要防"), ("/明年/怎么读", "明年 怎么读"),
                              ("/明年/标题", "明年 标题"), ("/明年/周期", "明年 周期")):
                if path.startswith(key):
                    return f"{topic} {name}"
    except (IndexError, KeyError):
        pass
    try:
        if topic == NAME["board2"]:
            if m := re.match(r"/利率/行\[(\d+)\]", path):
                return f"{topic} {disp['利率']['行'][int(m[1])]['名']}"
            for key, name in (("/利率/一句话", "一句话"), ("/利率/表头", "表头"), ("/利率/怎么读", "怎么读")):
                if path.startswith(key):
                    return f"{topic} {name}"
    except (IndexError, KeyError):
        pass
    return f"{topic} {path}"


def approve(note: str, details=()):
    if not note.strip() or len(note) > 40:
        raise SystemExit("认可要写一句 40 字内的标题，细节另写：review.py --approve \"标题\" \"细节1\" \"细节2\"")
    changes = diff(absorb=False)
    disps = {t["名"]: json.loads(cur_path(t).read_text())["显示"] for t in TOPICS
             if not t.get("置顶") and cur_path(t).exists()}
    lines = [f"## {dt.date.today().isoformat()} · {note.strip()}"] + [f"- {x}" for x in details if x.strip()]
    # 版面改了（有格子新增或删掉），按位置逐格对比会把不同的行错位比在一起，写出误导人的记录；这时只认人写的说明
    layout = any(c["原来"] is None or c["现在"] is None for c in changes if c["位置"] != "全部")
    if layout:
        lines.append("- 版面改了，逐格前后对比不适用，以上面几条为准")
    for c in ([] if layout else changes):
        last = re.split(r"[/\[]", c["位置"])[-1]
        if c["位置"] == "全部":
            lines.append(f"- {c['图']}：首次上板")
        elif last in SHOWN or re.search(r"/怎么读\[\d+\]$", c["位置"]):
            lines.append(f"- {where(c['图'], c['位置'], disps[c['图']])}：{c['原来'] if c['原来'] is not None else '（无）'}"
                         f" → {c['现在'] if c['现在'] is not None else '（删掉）'}")
    head, _, rest = LOG.read_text().partition("\n## ") if LOG.exists() else ("# 看板改动记录\n", "", "")
    LOG.write_text(head.rstrip() + "\n\n" + "\n".join(lines) + ("\n\n## " + rest if rest else "\n"))
    for t in TOPICS:
        if t["名"] in disps:
            approved_path(t).parent.mkdir(parents=True, exist_ok=True)
            approved_path(t).write_text(json.dumps(disps[t["名"]], ensure_ascii=False, indent=1))
    return diff()


if __name__ == "__main__":
    if "--approve" in sys.argv:
        i = sys.argv.index("--approve")
        ch = approve(sys.argv[i + 1] if len(sys.argv) > i + 1 else "", sys.argv[i + 2:])
    else:
        ch = diff()
    print("待复核", len(ch), "处")
    for c in ch[:40]:
        print(c["图"], c["位置"], "：", c["原来"], "→", c["现在"])
