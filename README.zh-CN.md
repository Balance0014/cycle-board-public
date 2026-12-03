# Cycle Board：比特币与经济周期结论看板

[English](README.md) | 简体中文

这是一套可运行的经济与加密周期统计看板，写给关注宏观和加密市场的人。它用公开的宏观、利率、商品和加密货币历史，计算「现在落在哪一格、历史上这种格子之后更常发生什么」，并出中文图。代码、口径、已算好的结论和图都在这个归档里。原始第三方数据文件不在归档里，程序会在你自己运行时去各来源下载。

公开维护身份：[Balance0014](https://github.com/Balance0014) · [X](https://x.com/balance0014)

想直接用大白话问？装上[加密研究技能包](https://github.com/Balance0014/crypto-research-skills)，Claude Code 和其他 AI 助手会读这个看板公开的数据，告诉你比特币现在处在周期的哪个位置，并附出处。

## 不是投资建议

这里的「涨」「跌」「有用」只表示历史样本里发生过的次数，不是对未来收益的承诺，也不是买卖建议。样本会改、指数会修订、有的序列很短。不要用它下单。

## 安装

需要 Python 3.11 或更新版本，以及能出图的 Chrome / Chromium。中文图建议安装 Noto CJK 或文泉驿字体。

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

依赖版本钉在 `requirements.txt`（`xlrd` 读席勒的 `.xls`，`certifi` 提供证书）。第三方库的许可证见 `NOTICES.md`，不在 MIT 范围里。

## 归档里有什么

不联网就能看：

- `results/`：已经算好的结论，含已认可版 `results/approved/`
- `看板/`：15 张图和同名悬停说明
- `data/sources.json`：来源名称、地址、行数、日期范围和校验值，不是价格序列本身
- `改动记录.md`

不在归档里，所以不能靠这份压缩包离线重算：

- `data/raw/`：FRED、席勒、Coin Metrics、世界银行、IMF 的原始文件
- `data/xen_state.json`：xen.pub 页面快照

## 重新计算

在线重算按 `pipeline/fetch.py` 逐条下载公开序列，再用美国财政部日收益率和 Coinbase 公开日线做第二来源核对。不使用密钥。这一步不访问 xen.pub。先读 `DATA.md`。

```bash
.venv/bin/python -I pipeline/run_all.py
```

顺序：下载 → 第二来源核对 → 计算 → 和已认可版对比 → 出图 → 验收。本机只把预览图写到 `build/预览/`，不改归档里的 `看板/`。只有设置了 `GITHUB_ACTIONS=true` 才改 `看板/`。

`--offline` 只使用已经放在 `data/raw/` 里的文件，不会改为去下载。缺哪条文件，就记哪条「这次没取到」，用到它的题目保留上一版，别的照常算：

```bash
.venv/bin/python -I pipeline/run_all.py --offline
```

这不是从空目录把 XEN 动态校准再跑一遍。XEN 现场校准依赖未附带的 xen.pub 快照；本版不抓该站。运行后周期题目可以按新下载的数据重算，XEN 保留已附带的结果表，并注明没有做现场校准。

## 坏一处只标一处

一条数据没下载到、一个网站不回话、一个题目算不出或出不了图、或它自己的验收没过：只有这个题目保留上一版的结果和图，别的题目照常更新。哪个题目、什么原因、从哪天起，写进 `results/broken.json` 和 `看板/状态.json` 的「出错」。只有全看板共用的检查没过，整次才算失败。

- 下载有时限（`pipeline/fetch.py` 的 `TIMEOUT` `PER_TRY` `BUDGET` `HOST_FAILS`）：同一个网站连着两条失败就这次不再连它，所有下载加起来最多 8 分钟。
- 第二来源每一项单独核：对方连不上或没给数记「没核成」，不算「对不上」。
- 数据按自己的公布节奏停太久（`fetch.MAX_AGE`）、来源改了旧历史，写进「数据问题」，不拦别的题目。来源改了旧历史会一直报到有人核过：`.venv/bin/python -I pipeline/fetch.py --ack`。官方定期重算旧值的序列在 `SERIES` 里标 `"会重估": True`，不报。

故意弄坏一处的自测（约 20 分钟，全程断网，在临时副本里跑，不改本目录；要先在线跑过一次，`data/raw/` 里有原始文件）：

```bash
.venv/bin/python -I pipeline/selftest.py
```

## 可选合成自检

不下载、不改 `results/`、不改 `看板/`：

```bash
.venv/bin/python -I tests/test_public_smoke.py
```

`demo/synthetic.py` 里的曲线标明是合成的，只给测试用。`run_all.py` 不会读它，它也不代替任何真实序列。

## 复核

```bash
.venv/bin/python -I pipeline/review.py
.venv/bin/python -I pipeline/review.py --approve "40 字内标题" "细节"
```

不写说明不能认可。认可会在 `改动记录.md` 最上面追加一条。

## macOS 菜单栏

仅 macOS，需要 Swift 编译器。`bash app/build_app.sh` 会把应用装到 `$HOME/Applications/美国四年周期.app`，并安装一个登录时打开的 LaunchAgent。程序崩了会被系统重新拉起；手动退出后不会被拉起。菜单读取的目录是 `$HOME/Library/Application Support/经济周期看板-菜单副本`（把本归档克隆到那里，并设置你自己的 git remote）。程序按 remote 执行 `git fetch` 和 `git reset --hard origin/main`，不会内置仓库地址或凭证。

菜单栏图标自己报警，只读 `看板/状态.json` 和今天的日期，不靠外部服务：

- 红＋⚠︎：自动更新超过 2 天没成功；某个题目连着 2 天保留上一版；本机 2 天同步不下来（红字写明是本机）；第二来源真核了对不上。
- 橙＋⚠︎：某个题目这一班保留上一版；某条数据停太久、这次没取到、第二来源没核成、来源改了旧历史；云端某一班没跑成；有结论待复核。
- 橙、不加 ⚠︎：行情报警（比如比特币跌破 200 周均线），下拉直接写结论。

## 维护手册

菜单下拉最后一行写着「跟维护助手说……」，照下面对应的情况查。原因写在 `看板/状态.json` 的「出错」「数据问题」「云端失败」；完整报错在 Actions 运行日志里搜「⚠︎」。

**情况一：红。** 看 `gh run list --workflow daily.yml -L 5`，失败的那次 `gh run view 运行编号 --log-failed`。「本机已 N 天没同步下来」：在菜单副本目录里 `git fetch origin main` 看报错（网络或登录）。「某题目已 N 天没更新」：照情况二查它。第二来源对不上：看 `results/crosscheck.json`，先查是不是对方改了旧历史，别放宽阈值。

**情况二：橙，某题目没更新 / 某数据有问题。** 「这次没取到」只出现一班不用管，连着几天多半是来源改了网址或格式，改 `pipeline/fetch.py` 的 `SERIES` 那一条。「停在某天」先去来源页面看是不是真没发新数。「算不出（缺数）」是来源缺某月某天，改那个题目的程序跳过并写明，不许补数。「出不了图」多半是页面超高，缩短文字。「来源改了旧数据」核过后 `.venv/bin/python -I pipeline/fetch.py --ack` 并提交 `data/sources.json`。「第二来源没核成」只出现一班不用管。「云端某一班没跑成」照情况一看日志。

**情况三：有结论待复核。** 见上面「复核」。

**情况四：XEN 没更新。** 公开版不抓 xen.pub，XEN 停在归档里的表，属正常。

改了出错处理（`run_all`、`render`、`acceptance`、`fetch`、`crosscheck`）要跑自测，全部通过才算。不许为了过验收放松检查或手填数字。

## fork 后工作流默认关闭

本仓每天自动更新两班：北京时间 7:17 和 13:17，第二班是备份。由 `.github/workflows/daily.yml` 的 `schedule` 定时触发，也可以手动运行（`workflow_dispatch`）。GitHub 默认不在 fork 里跑定时任务，所以 fork 之后要在 Actions 里手动启用，才会每天跑。整班没跑成时，最后一步在 `看板/状态.json` 记一笔「云端失败」，菜单马上提示。工作流使用仓库自带的 `GITHUB_TOKEN`，文件里没有密钥。

## 口径

中文口径、词表、验收和题目说明在 `METHODOLOGY.md`。改口径要改 `pipeline/defs.py`，并走复核。

## 常见问题

**比特币现在走到周期的哪一步？**  
看板用历史回答，不做预测：比特币价格相对 200 周均线的位置、距本轮周期顶部跌了多少、过去几轮从减半到顶部以及从顶部到底部各用了多久，以及价格跌破 200 周均线之后一年里涨过的频率。最新读数见图 [`看板/比特币周期/01 比特币这一轮走到哪.png`](<看板/比特币周期/01 比特币这一轮走到哪.png>) 和 `results/board4.json`。这是带日期的快照；要看今天的数，请运行流水线。

**这里的比特币 200 周均线说明什么？**  
说明现在价格在它之上还是之下，以及过去跌破它之后发生了什么。比特币的历史很短，所以很多格子给的是次数而不是概率。

**比特币四年周期结束了吗？**  
看板不判断某个规律会不会延续。它展示过去每一轮周期在时间和幅度上的对比，让你看到当前这一轮有多吻合；只有过了 `pipeline/defs.py` 里设定门槛的规律才会上板。

**除了比特币，还跟踪什么？**  
美国四年（总统）周期、衰退信号和经济周期、加息、金融状况、石油和黄金，数据来自 FRED、席勒、Coin Metrics、世界银行和 IMF。每个题目在 `看板/` 下有自己的图片文件夹。

**有 macOS 菜单栏应用吗？**  
有，仅限 macOS。它读取看板的状态文件，在更新失败或行情信号触发（比如比特币跌破 200 周均线）时变红或变橙。见 [macOS 菜单栏](#macos-菜单栏)。

**这是投资建议吗？**  
不是。每个数字都是历史样本里的次数，不是预测，也不是买卖的理由。

## 许可证

作者自己的代码用 MIT，见 `LICENSE`。数据条款、出处限制和第三方库声明分开，见 `DATA.md` 和 `NOTICES.md`。MIT 不覆盖数据，也不表示任何来源为本项目背书。

## 局限

- 规律要过 `pipeline/defs.py` 里的 `EDGE` 才上板；过不了的只留在明细。
- 月均价和当天价不是同一个数。金、油的表是月均。
- 金融状况指数的历史每周会重估，回测带有后见之明。
- 比特币、XEN 的样本短，很多格子不给概率。
- XEN 动态校准依赖 xen.pub 的逐日快照。公开版不附带这些快照，也不请求 xen.pub。已附带的 XEN 图是发布时算好的那一张，不能在没有快照时重新校准。见 `DATA.md`。

---

<!-- more-from:start -->
## 作者的更多项目

以下是 [Balance Zhao](https://github.com/Balance0014) 的开源工具。他是 AI 与加密内容创作者，研究抗量子区块链。新工具会发在 [X @balance0014](https://x.com/balance0014)。

- **加密研究：**[抗量子区块链地图](https://github.com/Balance0014/post-quantum-blockchains) · [Telegram 貔貅与跑路盘检测机器人](https://github.com/Balance0014/telegram-rug-checker) · **比特币与经济周期看板**（本仓库）
- **Claude Code 与 AI 智能体：**[检查「已完成」声明的 Claude Code Stop 钩子](https://github.com/Balance0014/claude-code-claim-check) · [Claude Code 用量报告与 /clear 提醒](https://github.com/Balance0014/claude-code-when-to-clear) · [一人 AI 公司手册](https://github.com/Balance0014/one-person-ai-company)
- **AI 视频与内容：**[给编程智能体用的讲解视频技能](https://github.com/Balance0014/source-to-explainer-video) · [AI 宠物短视频分镜技能](https://github.com/Balance0014/ai-pet-short-video-director) · [把英文视频翻成中文字幕](https://github.com/Balance0014/video-translation-x-post) · [把 GitHub 热门项目变成 X 帖子](https://github.com/Balance0014/github-to-x-posts)
- **找用户：**[Reddit 线索发现 Chrome 扩展](https://github.com/Balance0014/reddit-lead-finder)
<!-- more-from:end -->
