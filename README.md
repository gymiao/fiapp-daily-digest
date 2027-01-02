# Fiapp 每日内容云端定时推送

每天北京时间（`Asia/Shanghai`）早上 **9:00** 在 GitHub Actions 云端自动抓取 [https://fiapp.pro/zh](https://fiapp.pro/zh) **前一天**发布的全部可见动态，按时间与主题整理成结构化摘要：

- **云端自动归档**：每天自动保存到 `archive/YYYY-MM-DD.md`（及原始数据 `archive/YYYY-MM-DD.json`）并更新下方索引表，电脑关机也会照常运行，随时上线即可翻阅历史记录。
- **自动邮件推送**：同步发送排版清晰的 HTML 摘要邮件到指定邮箱（默认支持 Gmail SMTP）。
- **可选 AI 核心要点**：若配置了 `GEMINI_API_KEY`，还会在日报顶部自动生成精炼的中文核心要点与主题梳理；未配置时同样完整可用。

## 历史每日记录

<!-- ARCHIVE_TABLE_START -->
| 日期 (Asia/Shanghai) | 条数 | 核心亮点 | 完整记录 |
| :--- | :---: | :--- | :---: |
| `2027-01-01` | 41 | SHAZ 提交 SEC FORM4 文件；OSPN 提交 SEC FORM4 文件 | [查看日报](archive/2027-01-01.md) |
| `2026-12-31` | 45 | TE 提交 SEC 8K 文件（条款 5.02）；提交 SEC 13F 文件 | [查看日报](archive/2026-12-31.md) |
| `2026-12-30` | 43 | SNAP 提交 SEC 8K 文件（条款 1.01, 7.01, 9.01）；FRMI 提交 SEC 8K 文件（条款 1.01, 9.01） | [查看日报](archive/2026-12-30.md) |
| `2026-12-29` | 58 | 标准咨询小组会议纪要——2026年11月；日经平均大幅反弹，买盘扩散至半导体相关股票等，收于高位 | [查看日报](archive/2026-12-29.md) |
| `2026-12-28` | 38 | Strategy结束连续八周买入比特币的势头，继续回购STRC，金额达2.43亿美元；HTX 增加对 TRONt 的支持，开放 TRON 网络充值 | [查看日报](archive/2026-12-28.md) |
| `2026-12-27` | 32 | 币安何一回应用户永久封号质疑：多涉高风险地址或行为；数据：某新建钱包从Bybit提取约836万美元的VVV并全部质押 | [查看日报](archive/2026-12-27.md) |
| `2026-12-26` | 32 | 国内外重点经济指标：关注美国ISM以及日本和欧洲的物价与工资走势，探寻货币政策方向；欧元周度展望：或走弱，能源价格飙升引发的经济放缓担忧构成压力 | [查看日报](archive/2026-12-26.md) |
| `2026-12-25` | 33 | 【东京证券交易所】指定为受监管证券（确认）：不动泰特拉株式会社；政府将内阁宣传室相关经费列为61亿日元，超过本年度预算的8倍 | [查看日报](archive/2026-12-25.md) |
| `2026-12-24` | 63 | 单季利润创83.3万亿韩元纪录后，SK海力士(SKHY.US)拟2027年斥资100亿美元投向AI与半导体基金；苹果(AAPL.US)有望连涨四年！Yorkville Ives重申400美元目标价，看好消费者AI“收费站”定位 | [查看日报](archive/2026-12-24.md) |
| `2026-12-23` | 32 | Stephens因露台地板需求强劲，将Trex股票评级上调至“增持”；Intertek：瑞银在EQT收购取得进展后将该股评级下调至“中性” | [查看日报](archive/2026-12-23.md) |
| `2026-12-22` | 32 | DexFi披露攻击细节：两个管理签名账户遭入侵且约162万美元资产受影响；分析：中国卫星武器测试标志着新太空竞赛中的“斯普特尼克时刻” | [查看日报](archive/2026-12-22.md) |
| `2026-12-21` | 32 | EQS-DD：兰精集团（德语）；外汇：欧元汇率小幅上涨 | [查看日报](archive/2026-12-21.md) |
| `2026-12-20` | 32 | IBM股票在一个月内上涨约21%。以下是我现在对此的看法。；参议院确认特朗普提名的消费者金融保护局人选约翰逊及其他提名人 | [查看日报](archive/2026-12-20.md) |
| `2026-12-19` | 32 | eBay：首席技术官出售价值242,900美元的股票；Bitdeer一周内挖出并售出257枚BTC | [查看日报](archive/2026-12-19.md) |
| `2026-12-18` | 32 | 早间竞价：87%的利润率还不足以让圣诞老人开心；遭罢免的菲律宾副总统杜特尔特表示，她接受对自己的定罪，并未游说争取选票 | [查看日报](archive/2026-12-18.md) |
| `2026-12-17` | 32 | 现金储备不断增长，大型石油公司面临支出两难；GRAIL以每股91美元的价格发行3.5亿美元股票 | [查看日报](archive/2026-12-17.md) |
| `2026-12-16` | 32 | 真正的AGI来了？OpenAI Skydive 强得可怕！；意法半导体与 AWS 达成另一笔价值数十亿美元的激光技术交易 | [查看日报](archive/2026-12-16.md) |
| `2026-12-15` | 32 | 保险巨头大都会人寿披露数据泄露事件，网络攻击激增；H.C. Wainwright重申对Ionis Pharmaceuticals的买入评级，看好Tryngolza前景 | [查看日报](archive/2026-12-15.md) |
| `2026-12-13` | 32 | 埃克森美孚据报将批准莫桑比克和巴布亚新几内亚共计450亿美元LNG项目；礼来公司可能有一种新的重磅药物。你是否应该投资？ | [查看日报](archive/2026-12-13.md) |
<!-- ARCHIVE_TABLE_END -->

---

## 快速上线步骤（仅需 3 分钟）

### 1. 推送到你的 GitHub 仓库（建议设为 Private 私有仓库）

在 GitHub 新建一个空仓库（例如 `fiapp-daily-digest`），然后在本目录执行：

```bash
git remote add origin https://github.com/<你的用户名>/fiapp-daily-digest.git
git push -u origin main
```

### 2. 配置 GitHub Actions Secrets（用于发送邮件）

进入仓库的 **Settings → Secrets and variables → Actions → New repository secret**，添加以下 Secrets：

| Secret 名称 | 是否必填 | 说明 |
| :--- | :---: | :--- |
| `SMTP_USER` | **必填** | 发件邮箱，例如 `muzili98125@gmail.com` |
| `SMTP_PASS` | **必填** | Gmail **16 位应用专用密码**（注意不是登录密码；在 Google 账号开启两步验证后，前往 [App Passwords](https://myaccount.google.com/apppasswords) 生成） |
| `EMAIL_TO` | 可选 | 收件邮箱（默认发给 `SMTP_USER`，支持逗号分隔多个收件人） |
| `SMTP_HOST` | 可选 | SMTP 服务器地址（默认 `smtp.gmail.com`；QQ 邮箱填 `smtp.qq.com`，163 邮箱填 `smtp.163.com`） |
| `SMTP_PORT` | 可选 | SMTP 端口（默认 `465` SSL；若用 STARTTLS 可填 `587`） |
| `GEMINI_API_KEY` | 可选 | 如填入 Google AI Studio 免费 API Key，每天会在日报顶部额外生成 AI 核心摘要 |

### 3. 立即手动试跑一次

进入仓库的 **Actions → Fiapp 每日内容推送 → Run workflow**，点击运行即可立刻测试抓取、归档和发邮件。此后每天北京时间 **09:00**（UTC `01:00`）将自动在云端运行。

> **小提示**：GitHub Actions 免费套餐对公开/私有仓库均支持定时任务，但定时触发偶尔会有几分钟到十几分钟的队列延迟，属正常现象。

## 本地运行与调试

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# 仅抓取并生成昨日归档（不发邮件）
python -m src.main --skip-email
# 指定抓取某一天
python -m src.main --date 2026-12-13 --skip-email
```
