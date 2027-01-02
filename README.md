<div align="center">

# TrendRadar

聚合多平台热点，按关键词关注新闻。可直接部署到 GitHub Pages，也可自建动态服务器，订阅一手资讯、追踪热点并整理选题。

[![GitHub Stars](https://img.shields.io/github/stars/joyce677/TrendRadar?style=flat-square&logo=github&color=yellow)](https://github.com/joyce677/TrendRadar/stargazers)
[![GitHub Forks](https://img.shields.io/github/forks/joyce677/TrendRadar?style=flat-square&logo=github&color=blue)](https://github.com/joyce677/TrendRadar/network/members)
[![License](https://img.shields.io/badge/license-GPL--3.0-blue.svg?style=flat-square)](LICENSE)
[![最新版本](https://img.shields.io/github/v/release/joyce677/TrendRadar?style=flat-square&label=version)](https://github.com/joyce677/TrendRadar/releases)

[![企业微信通知](https://img.shields.io/badge/企业微信-通知支持-00D4AA?style=flat-square)](https://work.weixin.qq.com/)
[![Telegram通知](https://img.shields.io/badge/Telegram-通知支持-00D4AA?style=flat-square)](https://telegram.org/)
[![dingtalk通知](https://img.shields.io/badge/钉钉-通知支持-00D4AA?style=flat-square)](#)
[![飞书通知](https://img.shields.io/badge/飞书-通知支持-00D4AA?style=flat-square)](https://www.feishu.cn/)
[![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-自动化-2088FF?style=flat-square&logo=github-actions&logoColor=white)](https://github.com/joyce677/TrendRadar/actions)
[![GitHub Pages](https://img.shields.io/badge/GitHub_Pages-部署-4285F4?style=flat-square&logo=github&logoColor=white)](https://news.fengpt.eu.org/)
[![Docker](https://img.shields.io/badge/Docker-部署-2496ED?style=flat-square&logo=docker&logoColor=white)](https://hub.docker.com/)

**[打开热门新闻榜](https://news.fengpt.eu.org/)** · [GitHub 部署](#-使用方式) · [服务器部署](#常驻服务器) · [更新日志](#-更新日志) · [版本更新](https://github.com/joyce677/TrendRadar/releases) · [当日数据](api/trends.json) · [七日趋势](api/history.json) · [图片报告](img/news.jpg)

</div>

## 热点选题（可选）

**默认关闭。** 两版首页均为热门新闻榜，可单独使用事件追踪。服务器版的早期发现和历史复盘也可以独立使用。

- **GitHub 版** 在 [配置文件](config/config.yaml) 中将 `topics.enabled` 设为 `true`，下次运行工作流后会显示「热点选题」。改回 `false` 并重新运行，工作流会移除选题页面和对应的公开 JSON，停止选题分析及推送。历史提交中的文件仍在。
- **服务器版** 登录「管理后台」，勾选「启用热点选题」并保存。关闭后保留已有的选题、标签和备注，重新开启即可查看。飞书精选需单独开启。


打开「热点选题」可以查看最近一次采集往前 24 小时的选题，默认展示前 10 个，支持切换至最近 7 天内的单轮快照。点开标题，可查阅平台排名和对应报道。无需模型即可查看推荐依据、传播走势和报道来源。点击「复制创作提示词」会把标题、采集时间、上榜依据和来源链接整理为提示词，方便粘贴到常用的 AI 工具。复制操作在浏览器内完成。

**AI 创作建议可选。** 选题和[事件追踪](#ai-事件追踪可选)共用模型配置，不需要另一套密钥。服务器版还需要在管理后台勾选「AI 事件分析」。仅当该选题有通过校验的模型结果时，展示两种选题角度、推荐标题、差异化切入点和三步提纲。模型未配置、请求失败、该新闻未被选中或建议格式不完整时，仍可查看基础数据、复制提示词、收藏与导出。RSS 原文只进入订阅列表，不为每篇文章发起模型请求。

| 信号 | 入选条件 |
| --- | --- |
| 全网热议 | 至少 3 家平台同轮在榜 |
| 跨平台扩散 | 至少 2 家平台同时在榜，至少一家进入前 5 |
| 快速崛起 | 同平台连续两轮的同一标题提升至少 8 名，当前进入前 10 |
| 突然上榜 | 同平台过去 24 小时的采样中未观察到该标题，本轮进入前 3 |

没有上轮数据、间隔超过两小时或平台采集失败时，跳过相关平台的速度判断。首次采集时间和实际发生时间可能不同。平台上榜数是观测到的覆盖范围，多个平台也可能转载同一消息。标题、排名和模型摘要都需要核实。

点击书签可填写创作状态、标签和私人备注。「我的选题」可搜索和编辑收藏、查看新进展、导出单条 Markdown 或整库 JSON。点「删除」再确认会移除该条收藏和备注。GitHub 版把收藏保存在当前浏览器，清理站点数据前请导出备份。服务器版登录后可跨设备使用同一私人选题库。

### 本机同时运行两个版本

在项目根目录使用 Python 3.12 和独立虚拟环境。

```sh
python3 -m venv .radar/venv
.radar/venv/bin/python -m pip install -r requirements-server.txt
.radar/venv/bin/python preview.py
```

- [GitHub 版](http://127.0.0.1:8765/) 使用仓库中的已存快照生成预览。单独执行 `preview.py --build` 可重新生成静态目录 `.radar/pages`。
- [服务器版](http://127.0.0.1:8766/) 默认每 5 分钟检查本项目 GitHub 已发布的热榜，收到新时间戳才记录。RSS 默认为 15 分钟检查一次。服务只监听本机，首次打开[管理后台](http://127.0.0.1:8766/admin)可设置至少 10 个字符的管理员密码。预览模式禁用真实通知与事件模型调用。
- 运行数据位于 Git 忽略的 `.radar/server`。关闭终端前可用 Ctrl+C 一起停止两个站点，重启时保留 SQLite 数据。预览依赖 POSIX 环境。验证时额外运行 `.radar/venv/bin/python -m playwright install chromium` 和 `.radar/venv/bin/python -m unittest discover -s tests --buffer`。

### GitHub Actions

启用选题后，工作流随榜单发布 `topics.html` 和 `api/topics.json`。选题与推送共享一轮采集。每轮优先标注前 10 个入选话题中的待分组新标题，复用事件分析请求，可能增加模型输出用量。选题页在当前批次分析失败时仍可使用。

如需飞书精选，在 `config/config.yaml` 打开 `topics.enabled`、`notification.topic_push` 和通知总开关，配置飞书群自定义机器人或应用私聊。北京时间 09–12 时、18–21 时各选最多 3 条。当前覆盖至少 3 家平台、至少一家进入前 5 且新增加 2 家平台时可以额外提醒。群聊和私聊分别记录成功状态，同一目的地 24 小时内不重复提醒同一个选题。精选独立于原有日报的静默窗口，推送依据仓库关注词。GitHub 调度可能延迟。

### 常驻服务器

服务器版各页在前台每 8 秒查询一次 `/api/live`，只在对应数据变化时拉取最新内容。切回标签页会立即检查。网络故障时保留原画面并自动重试。回看历史快照不会跳到最新一轮，打开弹窗时更新会暂缓，后台日志可以独立刷新。GitHub Pages 版继续使用嵌入的静态快照，不访问同步接口。

**采集频率与网页更新频率独立。** 默认每 5 分钟检查热榜，每 15 分钟检查订阅。GitHub 数据源的实际更新时间取决于上游工作流。选择 GitHub 且未启用本地 AI 时，同步同目录的公开 `events.json` 供事件页查看，无额外模型调用。

使用 Docker Compose v2。在 `docker/.env` 中设置 `RADAR_ADMIN_PASSWORD`，使用至少 10 个字符的独立密码。可设置 `RADAR_BASE_URL` 为站点地址，按需加入已有的飞书、事件分析环境变量。请勿提交这些值。

```sh
docker compose --env-file docker/.env -f docker/compose.server.yml up -d --build
docker compose --env-file docker/.env -f docker/compose.server.yml logs -f collector
```

Web 服务默认绑定 `127.0.0.1:8766`，与本地预览使用同一端口。跨设备使用时配置自己的 HTTPS 反向代理，保留 Host，设置 `RADAR_HTTPS=1`。管理操作和私人选题需登录，热榜、订阅新闻和复盘页面公开可读。只添加可公开展示的 HTTPS RSS 或 Atom 地址。首次抓取最多 60 条，只建档，后续新条目命中关注词才会进入提醒。

- 在「管理后台」维护平台、频率、关键词、订阅和通知路由。可暂停自动任务、手动采集、预览飞书卡片或检查运行日志。AI 和飞书精选默认关闭。群聊和私聊可分别填写关键词，空格分隔，留空接收全部符合条件的内容。
- 初次部署默认直接从 NewsNow 采集。设置 `RADAR_SOURCE=github` 可改为读取仓库榜单，使用 `RADAR_GITHUB_URL` 指定兼容的公开 `api/trends.json` 地址。初始化后以后台保存的选项为准。
- 「早期发现」支持将公告手动关联至热榜，完全同名的标题会自动关联。「历史复盘」按 7、30、90 天搜索，查看传播次序、采样记录、覆盖峰值和每周选题。历史数据从启动后积累，默认保留 90 天。收藏长期保留，升级前可停止服务并备份 `radar` 数据卷。
- 新版网页服务与采集进程分离。原来的 `python main.py --serve-api` 也只读取最近发布的 JSON。原有单次运行和定时推送容器可继续使用 `docker/docker-compose.yml`。


## 热门新闻榜

![TrendRadar 桌面版，左侧自选关键词，中间切换三个榜单，右侧查看今日概览和飙升速览](_image/github-pages.png)

| 区域 | 怎么用 |
| --- | --- |
| [我的关注](https://news.fengpt.eu.org/#following) | 点击「自选」勾选关注词，选择保存在当前浏览器。全选后会自动包含新词。点击关键词跳到对应分组，窄屏上可左右滑动关键词栏。 |
| [全部热点](https://news.fengpt.eu.org/#all) | 搜索当天各平台收录的全部标题，包括没有命中关注词的报道。可按来源筛选或只看新增。 |
| [飙升榜](https://news.fengpt.eu.org/#rising) | 比较同一平台连续两批都出现的同名新闻，按上升名次或当前排名排序。当天首批与前一天末批比较。连续上榜次数统计今天和前一天的快照。 |
| 合并相似 | 折叠来自不同平台、标题相同或高度相似的报道。点击「几家平台报道」可展开原文链接。需要逐条查看时，关闭「合并相似」。 |
| 今日概览 | 显示各平台当日累计新闻和本次新增数。在「我的关注」中只选部分关键词时，这两项只统计所选词的匹配新闻。 |
| 近 7 天关键词趋势 | 展开榜单底部的折线图，选择关键词查看每日匹配数。缺失日期不连线，空心点表示当天有部分来源抓取失败。 |

标题末尾的火焰表示这条新闻当天在来源平台登过榜首。`NEW` 表示本次有新增报道。缺少上一批数据的平台不标新增。

**怎样理解合并后的条数？** 截图中各平台累计收录 255 条新闻，41 条命中关注词。合并相似报道后，「我的关注」显示 38 条，概览仍按原始报道计数。

网页上的「自选」只影响当前浏览器。要增加监控词或调整推送规则，请编辑 [config/frequency_words.txt](config/frequency_words.txt)。

### AI 事件追踪（可选）

![TrendRadar 事件追踪，左侧选择事件，中间查看 AI 进展摘要和事件时间线，右侧查看在榜走势和报道来源](_image/event-tracking.png)

热门新闻榜和可选的选题页都可独立于模型使用。首次分析成功并部署后，首页右上角会出现「[事件追踪](https://news.fengpt.eu.org/events.html)」。打开后可以回看最近 7 天的采集快照，展开时间线核对原始报道，按平台筛选或给事件加星。星标只保存在当前浏览器。事件分组和进展摘要基于新闻标题，可能遗漏或误判，请通过「查看依据」核对原始来源。

同一进展的补充报道会归到原时间线节点，有新事实时才新增节点。展开节点可查看各家媒体的收录时间，切换快照可回看当时已收录的报道。

在仓库的 **Settings → Secrets and variables → Actions → Secrets → New repository secret** 添加所选方式的配置。工作流只读取 **Repository secrets**，填在 **Variables** 下的值不会生效。本地测试可以在项目根目录的 `.env` 中填写同名变量，进程环境变量优先。

两套配置可以同时保留。**`EVENT_PROVIDER` 决定使用哪一套**，每轮只请求所选服务，失败时沿用上次快照，不自动切换服务。

| `EVENT_PROVIDER` 的值 | 使用的接口 |
| --- | --- |
| 未设置、留空或 `openai` | 方式一 · OpenAI 兼容的 Responses API 模型渠道 |
| `cloudflare` | 方式二 · Cloudflare Workers AI |
| 其他值 | 跳过调用并提示配置错误 |

**方式一 · OpenAI 兼容的 Responses API 模型渠道**

使用你信任且支持 [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create) 的服务。已配置的用户无需改动。

| Repository secret 名称 | 填写内容 |
| --- | --- |
| `EVENT_API_URL` | HTTPS 接口基础地址，例如 `https://api.openai.com/v1`。也可直接填完整的 `https://api.openai.com/v1/responses`。 |
| `EVENT_MODEL_ID` | 服务商提供的、支持非流式 Responses 请求的模型 ID。 |
| `EVENT_API_KEY` | API 密钥原值，省略 `Bearer` 前缀。避免写入网址、代码或命令行。 |

**方式二 · [Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/)**（免费）

在 [Workers AI 控制台](https://dash.cloudflare.com/?to=/:account/ai/workers-ai) 选择 **Use REST API**，复制 Account ID，并通过 **Create a Workers AI API Token** 创建令牌。使用自定义令牌时，需要对应账户的 Workers AI 读取和编辑权限。

```dotenv
EVENT_PROVIDER=cloudflare
EVENT_CF_ACCOUNT_ID=替换为32位账户ID
EVENT_CF_API_TOKEN=替换为令牌原值
EVENT_CF_MODEL_ID=@cf/zai-org/glm-4.7-flash
```

| 日志内容 | 如何判断 |
| --- | --- |
| 跳过大模型调用 | 未启用、配置不全、榜单已处理或没有待分组的新标题。无新标题时仍会记录排名和采集时间。 |
| 开始调用大模型 | 可查看本轮使用的渠道、待分组标题数和参考的历史事件数。示例中的 GLM-4.7-Flash 在首次和增量分析时均关闭额外推理，以降低超时风险。 |
| 模型服务返回 HTTP 408 | 服务端返回超时响应。若仅提示「模型服务请求超时」，表示客户端在连接或等待响应时超时。 |
| 模型服务返回 HTTP 429 或 503 | 429 通常表示限流或额度不足，503 表示服务暂不可用。 |
| 模型返回若干组，保留部分分组 | 两种渠道都按返回顺序保留最多 12 个合格事件。多组引用同一报道或同一历史事件时，冲突组都暂缓入库。下轮仍在榜的相关报道会重新参与分组。 |
| 接口返回 HTTP 200，随后提示生成未完成或输出校验失败 | 模型未完成生成、响应格式错误或全部分组均无效。日志会说明原因，事件页沿用上次成功的快照。 |
| 大模型调用成功，返回 0 个事件 | 模型完成了分析，本轮没有识别出可追踪的新进展。 |
| 归档写入成功、事件页已生成 | 查看新增和更新事件数，以及事件页采用的快照时间。写入失败会单独提示。 |

工作流只在分析步骤注入模型配置。密钥随 HTTPS 请求的授权头发送，禁用重定向。Responses 请求设置 `store: false`。请确认服务商的数据保留政策和计费规则。读者打开页面不会调用模型。公开产物包括 `events.html` 和用于跨轮追踪的 `api/events.json`，其中包含榜单标题、原始链接、排名和生成的摘要。

- **模型请求失败**时，例如遇到限流、连接超时或返回格式错误，已有事件页会保留上次成功的结果并提示延迟。首次调用失败时不显示入口。
- **关闭追踪**时，移除 `EVENT_PROVIDER` 和默认方式的三项配置，再运行默认分支工作流。页面、入口和当前事件归档会被移除，历史提交仍保留。选择 Cloudflare 但未填全凭据时会保留上次快照。
- **本地运行**时，先执行 `python -m pip install -r requirements.txt`，填好根目录的 `.env`，再运行 `python main.py --update-events`。这一步读取已有的 `api/trends.json` 和 `api/history.json`，更新本地归档和页面，不会重新抓取或推送。`.env` 已被 Git 忽略，请勿提交或分享。

本项目基于 [sansan0/TrendRadar](https://github.com/sansan0/TrendRadar) 扩展。欢迎通过 [Issues](https://github.com/joyce677/TrendRadar/issues) 反馈问题。

<details>
<summary>查看原项目致谢名单</summary>

### 数据支持

本项目使用了 [newsnow](https://github.com/ourongxing/newsnow) 项目提供的 API 接口获取多平台数据

### 推广助力

感谢以下社区和个人推荐原项目：

- [LinuxDo 社区](https://linux.do/) - 技术爱好者的聚集地
- [阮一峰周刊](https://github.com/ruanyf/weekly) - 技术圈有影响力的周刊

### 观众支持

> 感谢以下热心观众的信任与支持

|           点赞人            |  金额  |  日期  |             备注             |
| :-------------------------: | :----: | :----: | :-----------------------: |
|           *下            |  1  | 2025.8.30  |           |
|           2*D            |  88  | 2025.8.13 下午 |           |
|           2*D            |  1  | 2025.8.13 上午 |           |
|           S*o            |  1  | 2025.8.05 |   支持一下        |
|           *侠            |  10  | 2025.8.04 |           |
|           x*x            |  2  | 2025.8.03 |  trendRadar 好项目 点赞          |
|           *远            |  1  | 2025.8.01 |            |
|           *邪            |  5  | 2025.8.01 |            |
|           *梦            |  0.1  | 2025.7.30 |            |
|           **龙            |  10  | 2025.7.29 |      支持一下      |

</details>


## ✨ 核心功能

### **全网热点聚合**

- 今日头条
- 百度热搜
- 华尔街见闻
- 澎湃新闻
- bilibili 热搜
- 财联社热门
- 凤凰网
- 贴吧
- 微博
- 抖音
- 知乎

默认监控 11 个主流平台，如想额外增加，可看最下方的**自定义监控平台**

### **智能推送策略**

**三种推送模式**：

- **📈 投资者/交易员** → 选择 `incremental`，仅在有新增的匹配新闻时接收通知
- **📰 自媒体人/内容创作者** → 选择 `current`，查看本轮仍在榜的匹配新闻
- **📋 企业管理者/普通用户** → 选择 `daily`，查看当天截至本轮的全部匹配新闻

四个渠道使用相同的筛选规则，没有匹配内容时都不推送。飞书直发卡片、钉钉和 Telegram 逐条列出各来源的报道。企业微信和旧版飞书机器人助手流程会合并相似报道。

**怎样判断新增？** 同一平台的标题须在本轮上榜、上轮未上榜且当天首次出现。跨天首轮会与昨天最后一轮比较。首次运行或某个平台缺少上轮数据时，该平台本轮不标新增。

**每天只收一次日报**时，在 [config/config.yaml](config/config.yaml) 中选择 `report.mode: daily`，再将 `notification.silent_push` 下的 `enabled` 和 `once_per_day` 都设为 `true`，并设置北京时间推送窗口。默认关闭静默推送，`daily` 会在每次调度有匹配内容时发送累计日报。

**静默推送模式**：

支持时间窗口控制，避免非工作时间的消息打扰：

- **时间范围控制**：设定推送时间窗口（如 9:00-18:00），仅在指定时间内推送
- **适用场景**：
  - 时间内每次执行都推送
  - 时间范围内只推送一次

### **精准内容筛选**

设置个人关键词（如：AI、比亚迪、教育政策），只推送相关热点，过滤无关信息

### **多渠道实时推送**

支持**企业微信**、**飞书**、**钉钉**、**Telegram**，消息直达手机

### 网页与手机通知

下载仓库后，直接用浏览器打开 [index.html](index.html) 即可查看上次同步的榜单，搜索、筛选和趋势图均可离线使用。需要在线查看时，可在自己的仓库启用 GitHub Actions 和 GitHub Pages。

| 手机版 · 我的关注 | 飞书卡片 · 第 1 批 | 飞书卡片 · 第 2 批 |
| :---: | :---: | :---: |
| <img src="_image/dashboard-mobile.png" width="309" alt="手机端的今日概览、横向关键词导航和榜首火焰标记"> | <img src="_image/feishu-card-1.png" width="241" alt="飞书热点速览卡片，展示本轮统计和第 01 至 10 条报道"> | <img src="_image/feishu-card-2.png" width="210" alt="飞书续卡从第 11 条开始，保留新闻来源、排名、关注和事件追踪入口"> |

飞书卡片为真实榜单数据的本地渲染截图。12 月 30 日 05:53 这轮共收录 331 条新闻，新增 8 条，19 条匹配关注词。群聊和私聊都会收到相同的两张卡片，点击标题可读原文。

### **减少 APP 依赖**

从"被算法推荐绑架"变成"主动获取自己想要的信息"

**适合人群：** 投资者、自媒体人、企业公关、关心时事的普通用户

**典型场景：** 股市投资监控、品牌舆情追踪、行业动态关注、生活资讯获取

<details>
<summary><strong>👉 推送格式说明</strong></summary>

### 飞书群聊和私聊直发

GitHub Actions 使用本轮抓取的结构化新闻生成飞书卡片 JSON 2.0，直接发给已配置的群自定义机器人和应用机器人。无需部署中转服务或发布 CardKit 模板。横幅使用飞书托管的图片，修改 CardKit 草稿不会自动修改项目版式。

- 每张卡片最多 10 条。按完整请求体大小提前分卡，跨卡连续编号。每个平台命中的报道都有独立条目，标题可跳转到可用的原文链接。
- 「今日收录」和「本次新增」统计所有平台。「我的关注」为本轮所选模式下匹配的总条数。每张卡片重复本轮统计，阅读时无需相加。
- 「查看全部关注」和长图显示当日榜单。长图生成失败时隐藏长图链接，只有已生成事件页时才显示「事件追踪」。

### 企业微信和旧版飞书机器人助手流程

两端与 Web 和 API 使用同一批新闻。默认的 `daily` 模式会发送配置文件中所有匹配的关注分组，网页上个人勾选的关键词只影响当前浏览器。消息较长时会自动分批，首批包含概览和链接，续批保留分组标题与编号。

```text
今日概览 · 当日汇总
最近同步 2026-12-29 08:54:08（北京时间）
各平台今日新闻总量 399 条 · 本次新增 49 条
我的关注 · 59 条匹配新闻 · 合并后 53 条
打开网页 · 查看长图

人工智能 · 3 条新闻

1. 科技公司发布新模型 🔥 NEW
百度热搜 · 最高排名 1 · 08时04分 ~ 08时54分 · 上榜 2 次 · 2 家平台报道
```

- 「今日概览」统计各平台当日累计收录和本次新增，包含未命中关注词的新闻。「我的关注」单独统计本次推送的匹配数和合并后条数。
- 同一分组按当日最高排名排序，相似报道只列一条。🔥 表示该报道当天登过榜首。任一合并来源本次有新增，就在标题旁标记 `NEW`。在网页上可以展开其他来源。
- 将 `app.base_url` 设为已部署的网站地址，消息中即可打开「我的关注」网页和当日长图。截图失败时只附网页链接。网页和长图一直展示当日完整榜单，推送范围由 `report.mode` 决定。
- GitHub Actions 先发布本次抓取结果，再检查线上 API 的同步时间。若暂未确认站点更新，消息会标明链接可能延迟。单独运行 `--generate-json` 或请求 API 不会触发推送。

</details>

<details>
<summary><strong>👉 项目相关推荐</strong></summary>
<br>

>**AI 开发：**
- 如果你有小众需求，完全可以基于我的项目自行开发，零编程基础的也可以试试
- 我所有的开源项目或多或少都使用了自己写的**AI辅助软件**来提升开发效率，这款工具已开源
- **核心功能**：迅速筛选项目代码喂给AI，你只需要补充个人需求即可
- **项目地址**：[https://github.com/sansan0/ai-code-context-helper](https://github.com/sansan0/ai-code-context-helper)

</details>

## 📝 更新日志

这里保留最近 3 个版本。更早的记录请查看[历史更新](CHANGELOG.md)，各版本源码见 [GitHub Releases](https://github.com/joyce677/TrendRadar/releases)。

<!-- 发版时在下方最前面添加新版说明并更新 version。提交前运行 python3 scripts/changelog.py 即可归档旧版。发布工作流也会自动归档。 -->

### 2027/01/02 · v3.0.0 · 动态服务器版与可选热点选题

- **两种部署方式**。GitHub Actions 和 Pages 继续生成静态新闻榜，现有配置可继续使用。新增 Docker Compose 服务器版，支持在线管理采集任务、关键词、订阅源和通知渠道。
- **网页自动更新**。服务器版前台页面每 8 秒检查一次变化，保留当前搜索、筛选、历史快照和未保存的输入。新闻采集独立运行，打开页面不会触发抓取或调用模型。
- **早期发现与历史复盘**。服务器版支持 RSS 和 Atom 订阅，可关联官方公告与热榜新闻，检索近 90 天的上榜记录、传播顺序和覆盖峰值。
- **热点选题默认关闭**。GitHub 版在 `config/config.yaml` 设置 `topics.enabled: true`，服务器版在管理后台开启。支持按跨平台覆盖和排名变化筛选热点、收藏、备注、导出素材及可选的飞书精选提醒。
- **创作提示词可直接复制**。无需模型即可查看推荐依据、走势和来源。选题复用事件追踪的模型配置，收到有效 AI 建议后再展示推荐标题、差异化切入点和写作提纲。
- **升级提示**。请同步完整源码和配置示例。原有 Docker 部署需要重建镜像。使用 `--serve-api` 的用户请另行安排定时采集，查询接口仅读取最近生成的榜单。

### 2026/12/30 · v2.4.1 · 修复飞书卡片发送和定时抓取测试

- 修复事件追踪页加载较慢时，浏览器测试过早读取空标题，导致 GitHub Actions 跳过本轮抓取、网页更新和消息推送的问题。
- 测试会等待标题和时间线渲染完成，仍会逐字检查标题并验证特殊字符转义。已有部署无需修改模型或通知配置。
- 修正飞书卡片的分栏权重和图片组件参数，保留原版式及全量分卡。飞书拒收时会记录对应渠道、批次和错误码，网页发布结果仍然保留。
- Actions 的离线测试通过时会收起模拟发送日志。实际发送记录集中在通知步骤，仅针对已配置的渠道。

### 2026/12/30 · v2.4.0 · 飞书卡片直发与 AI 事件追踪

- GitHub Actions 可将新版山水卡片直发到**飞书群聊和私聊**。现有群自定义机器人沿用原 Webhook。要同时开启私聊，请配置飞书自建应用的 `FEISHU_APP_ID`、`FEISHU_APP_SECRET` 和收件人的 `FEISHU_OPEN_ID`。
- 三种模式下，飞书卡片都会列出**所有匹配报道**。每张最多 10 条，过长自动分卡并连续编号。可以从卡片打开原文、当日榜单、长图和已启用的事件追踪页。
- 新增可选的 **AI 事件追踪**。配置 Responses API 后，可查看最近 7 天的事件时间线和报道来源。模型请求失败不会中断普通新闻发布和通知。
- 统一了跨天新增和在榜判断，修复了新一天重复推送、抓取失败时误发旧榜和没有关键词命中时发送空日报的问题。
- 升级时请同步完整源码和根目录的 `version` 文件。Docker 用户需要重新构建镜像。旧版飞书机器人助手流程继续支持原有四个变量。

## 🚀 使用方式

1. **Fork 本项目**到你的 GitHub 账户

   - 点击本页面右上角的"Fork"按钮

2. **设置通知渠道的 GitHub Secrets（只看网页可跳过）**：

   在你 Fork 后的仓库中，进入 `Settings` > `Secrets and variables` > `Actions` > `New repository secret`，然后根据需要配置以下任一或多个通知平台：

   可以同时配置多个平台，系统会向所有配置的平台发送通知。

   <details>
   <summary> <strong>👉 企业微信机器人</strong>（配置最简单最迅速）</summary>
   <br>

   **GitHub Secret 配置：**
   - 名称：`WEWORK_WEBHOOK_URL`
   - 值：你的企业微信机器人 Webhook 地址

   **机器人设置步骤：**

   #### 手机端设置：
   1. 打开企业微信 App → 进入目标内部群聊
   2. 点击右上角"…"按钮 → 选择"群机器人"
   3. 点击"添加" → 点击"新建" → 设置机器人昵称
   4. 复制 Webhook 地址，配置到上方的 GitHub Secret 中

   #### PC 端设置流程类似
   </details>

   <details>
   <summary> <strong>👉 飞书机器人</strong>（群聊、私聊，也可同时启用）</summary>
   <br>

   在 **Settings → Secrets and variables → Actions → Repository secrets** 中按需要添加以下配置。群聊和私聊共用同一份卡片内容，分别向飞书发送。

   | 发送到 | Repository secret | 填写内容 |
   | --- | --- | --- |
   | 群聊 | `FEISHU_WEBHOOK_URL` | [群自定义机器人](https://open.feishu.cn/document/client-docs/bot-v3/add-custom-bot) 的完整 HTTPS Webhook，路径含 `/open-apis/bot/`。已有此配置可直接升级。 |
   | 私聊 | `FEISHU_APP_ID` | 飞书企业自建应用的 App ID。 |
   | 私聊 | `FEISHU_APP_SECRET` | 同一应用的 App Secret。 |
   | 私聊 | `FEISHU_OPEN_ID` | 收件人在该应用下的 Open ID，通常以 `ou_` 开头。 |

   **只发群聊**时，添加群自定义机器人并填写第一项即可。群机器人只能发到所在群。若启用了关键词校验，请使用每批消息都包含的关键词，例如「关注新闻」。当前不支持额外的 Webhook 签名校验。

   **启用私聊**时，完成以下设置。

   1. 在 [飞书开发者后台](https://open.feishu.cn/app) 创建企业自建应用，启用机器人能力。申请应用身份权限「以应用的身份发消息」`im:message:send_as_bot`，将收件人加入应用可用范围，发布应用版本并按企业要求完成审批。
   2. 在「凭证与基础信息」查看 App ID 和 App Secret。按[获取 Open ID 的说明](https://open.feishu.cn/document/uAjLw4CM/ugTN1YjL4UTN24CO1UjN/trouble-shooting/how-to-obtain-openid)在 API 调试台选择同一个应用和收件人，取得对应的 Open ID。不同应用下的 Open ID 不能混用。
   3. 将私聊三项保存到 Repository secrets。保留群 Webhook 即可同时发群聊和私聊。只需私聊时可不配置 Webhook。

   **排查发送结果**时，查看 **Hot News Crawler → Send notifications from published reports** 的「飞书群」和「飞书私聊」记录。离线测试会模拟各渠道和收发故障，测试通过时只显示测试结果。私聊配置不全时会提示缺少的变量名。某一路发送失败时，另一路仍会尝试发送。失败的通知会保留错误状态，已发布的网页仍可访问。

   只有通知步骤能读取上述配置。应用机器人每轮获取一次[短期访问令牌](https://open.feishu.cn/document/uAjLw4CM/ukTMukTMukTM/authentication-management/access-token/tenant_access_token)，用于调用[发送消息接口](https://open.feishu.cn/document/server-docs/im-v1/message/create)。无需配置回调服务器。请勿把凭据或收件人 ID 写入公开仓库。

   **旧版机器人助手流程**仍支持不含 `/open-apis/bot/` 的流程 Webhook，继续发送 `content.text`、`content.total_titles`、`content.timestamp`、`content.report_type` 四个变量。

   </details>

   <details>
   <summary> <strong>👉 钉钉机器人</strong></summary>
   <br>

   **GitHub Secret 配置：**
   - 名称：`DINGTALK_WEBHOOK_URL`
   - 值：你的钉钉机器人 Webhook 地址

   **机器人设置步骤：**

   1. **创建机器人（仅 PC 端支持）**：
      - 打开钉钉 PC 客户端，进入目标群聊
      - 点击群设置图标（⚙️）→ 往下翻找到"机器人"点开
      - 选择"添加机器人" → "自定义"

   2. **配置机器人**：
      - 设置机器人名称
      - **安全设置**：
        - **自定义关键词**：设置 "热点"

   3. **完成设置**：
      - 勾选服务条款协议 → 点击"完成"
      - 复制获得的 Webhook URL
      - 将 URL 配置到 GitHub Secrets 中的 `DINGTALK_WEBHOOK_URL`

   **注意**：移动端只能接收消息，无法创建新机器人。
   </details>

   <details>
   <summary> <strong>👉 Telegram Bot</strong></summary>
   <br>

   **GitHub Secret 配置：**
   - 名称：`TELEGRAM_BOT_TOKEN` - 你的 Telegram Bot Token
   - 名称：`TELEGRAM_CHAT_ID` - 你的 Telegram Chat ID

   **机器人设置步骤：**

   1. **创建机器人**：
      - 在 Telegram 中搜索 `@BotFather`（大小写注意，有蓝色徽章勾勾，有类似 37849827 monthly users，这个才是官方的，有一些仿官方的账号注意辨别）
      - 发送 `/newbot` 命令创建新机器人
      - 设置机器人名称（必须以"bot"结尾，很容易遇到重复名字，所以你要绞尽脑汁想不同的名字）
      - 获取 Bot Token（格式如：`123456789:AAHfiqksKZ8WmR2zSjiQ7_v4TMAKdiHm9T0`）

   2. **获取 Chat ID**：

      **方法一：通过官方 API 获取**
      - 先向你的机器人发送一条消息
      - 访问：`https://api.telegram.org/bot<你的Bot Token>/getUpdates`
      - 在返回的 JSON 中找到 `"chat":{"id":数字}` 中的数字

      **方法二：使用第三方工具**
      - 搜索 `@userinfobot` 并发送 `/start`
      - 获取你的用户 ID 作为 Chat ID

   3. **配置到 GitHub**：
      - `TELEGRAM_BOT_TOKEN`：填入第 1 步获得的 Bot Token
      - `TELEGRAM_CHAT_ID`：填入第 2 步获得的 Chat ID
   </details>

3. **配置关键词和设置**:

    - **关键词配置**: 修改 `config/frequency_words.txt` 文件，添加你关心的关键词
    - **运行模式配置**: 在 `config/config.yaml` 中修改 `report.mode` 设置：
      | 模式 | 推送时机 | 显示内容 | 适用场景 |
        |------|----------|----------|----------|
        | **当日汇总模式**<br/>`daily` | 当日有匹配时推送 | 当日所有匹配新闻，标记新增 | 日报总结<br/>全面了解当日热点趋势 |
        | **当前榜单模式**<br/>`current` | 本轮有匹配时推送 | 本次仍在榜的匹配新闻，标记新增 | 实时热点追踪<br/>了解当前最火的内容 |
        | **增量监控模式**<br/>`incremental` | 有新增才推送 | 新出现的匹配频率词新闻 | 避免重复信息干扰<br/>高频监控场景 |
   
    <details>
    <summary><strong>👉 frequency_words.txt 配置教程</strong></summary>
    <br>

    在 `frequency_words.txt` 文件中配置监控的关键词，支持三种语法和词组功能。

    ### 📋 基础语法说明

    #### 1. **普通关键词** - 基础匹配
    ```txt
    华为
    OPPO
    苹果
    ```
    **作用：** 新闻标题包含其中**任意一个词**就会被捕获

    #### 2. **必须词** `+词汇` - 限定范围  
    ```txt
    华为
    OPPO
    +手机
    ```
    **作用：** 必须同时包含普通词**和**必须词才会被捕获

    #### 3. **过滤词** `!词汇` - 排除干扰
    ```txt
    苹果
    华为
    !水果
    !价格
    ```
    **作用：** 包含过滤词的新闻会被**直接排除**，即使包含关键词

    ### 🔗 词组功能 - 空行分隔的重要作用

    **核心规则：** 用**空行**分隔不同的词组，每个词组独立统计

    #### 示例配置：
    ```txt
    iPhone
    华为
    OPPO
    +发布

    A股
    上证
    深证
    +涨跌
    !预测

    世界杯
    欧洲杯
    亚洲杯
    +比赛
    ```

    #### 词组解释及匹配效果：

    **第1组 - 手机新品类：**
    - 关键词：iPhone、华为、OPPO
    - 必须词：发布
    - 效果：必须包含手机品牌名，同时包含"发布"

    **匹配示例：**
    - ✅ "iPhone 15正式发布售价公布" ← 有"iPhone"+"发布"
    - ✅ "华为Mate60系列发布会直播" ← 有"华为"+"发布"
    - ✅ "OPPO Find X7发布时间确定" ← 有"OPPO"+"发布"
    - ❌ "iPhone销量创新高" ← 有"iPhone"但缺少"发布"

    **第2组 - 股市行情类：**  
    - 关键词：A股、上证、深证
    - 必须词：涨跌
    - 过滤词：预测
    - 效果：包含股市相关词，同时包含"涨跌"，但排除包含"预测"的内容

    **匹配示例：**
    - ✅ "A股今日大幅涨跌分析" ← 有"A股"+"涨跌"
    - ✅ "上证指数涨跌原因解读" ← 有"上证"+"涨跌"
    - ❌ "专家预测A股涨跌趋势" ← 有"A股"+"涨跌"但包含"预测"
    - ❌ "A股成交量创新高" ← 有"A股"但缺少"涨跌"

    **第3组 - 足球赛事类：**
    - 关键词：世界杯、欧洲杯、亚洲杯
    - 必须词：比赛
    - 效果：必须包含杯赛名称，同时包含"比赛"

    **匹配示例：**
    - ✅ "世界杯小组赛比赛结果" ← 有"世界杯"+"比赛"
    - ✅ "欧洲杯决赛比赛时间" ← 有"欧洲杯"+"比赛"
    - ❌ "世界杯门票开售" ← 有"世界杯"但缺少"比赛"

    ### 🎯 配置技巧

    #### 1. **从宽到严的配置策略**
    ```txt
    # 第一步：先用宽泛关键词测试
    人工智能
    AI
    ChatGPT

    # 第二步：发现误匹配后，加入必须词限定
    人工智能  
    AI
    ChatGPT
    +技术

    # 第三步：发现干扰内容后，加入过滤词
    人工智能
    AI  
    ChatGPT
    +技术
    !广告
    !培训
    ```

    #### 2. **避免过度复杂**
    ❌ **不推荐：** 一个词组包含太多词汇
    ```txt
    华为
    OPPO
    苹果
    三星
    vivo
    一加
    魅族
    +手机
    +发布
    +销量
    !假货
    !维修
    !二手
    ```

    ✅ **推荐：** 拆分成多个精确的词组
    ```txt
    华为
    OPPO
    +新品

    苹果
    三星  
    +发布

    手机
    销量
    +市场
    ```

    </details>


4. **启动抓取并发布网页**：

   - 在仓库的 **Actions** 页面启用工作流，选择 **Hot News Crawler → Run workflow** 手动运行一次。此后[工作流](.github/workflows/crawler.yml)默认每小时运行一次。
   - 如需发布网页，在 **Settings → Pages** 选择 **Deploy from a branch**，将来源设为 `main` 分支的根目录 `/ (root)`。使用自己的域名时更新 [CNAME](CNAME)，使用默认 Pages 域名时移除该文件。
   - 将 [config/config.yaml](config/config.yaml) 的 `app.base_url` 设为站点地址，例如 `https://用户名.github.io/TrendRadar`，以便生成正确的图片报告链接。

5. **查看结果**：

   打开 Pages 站点浏览榜单。每次抓取的原始记录和 HTML 报告保存在 `output/`，启用通知后会按所选模式推送。

   | 站点路径 | 内容 |
   | --- | --- |
   | [index.html](index.html) | 内嵌当日数据和历史记录的热门新闻榜。 |
   | [api/trends.json](api/trends.json) | 当日总量 `total_titles_processed`、本次新增量 `total_new_titles`、关键词组 `keyword_groups` 和匹配新闻 `trends`。未匹配的新闻在 `other_titles` 中。每条的 `current_rank`、`previous_rank` 分别记录本批和上一批的名次，`is_new` 表示本次新增。 |
   | [api/history.json](api/history.json) | 按北京时间保留最近 7 天的关键词匹配数。同一天多次同步会更新当天记录。 |
   | `output/日期/html/当日汇总.html` | 可离线打开的单栏日报。顶部是「今日概览」，下方是完整的「我的关注」，可展开相似报道、点击标题打开原文。首页自选关键词不影响日报。 |
   | [img/news.jpg](img/news.jpg) | 顶部「今日概览」显示各平台总量、本次新增数和最近同步时间（北京时间），下方是「我的关注」的全部分组，默认合并相似报道。读取图片时请使用 `api/trends.json` 中的完整 `report_image_url`，保留随同步时间更新的 `?v=` 参数，避免读到缓存的旧图。 |

<details>
<summary><strong>👉 自定义监控平台</strong></summary>

### 🔧 自定义监控平台

本项目的资讯数据来源于 [newsnow](https://github.com/ourongxing/newsnow) ，你可以点击[网站](https://newsnow.busiyi.world/)，点击[更多]，查看是否有你想要的平台。 

具体添加可访问 [项目源代码](https://github.com/ourongxing/newsnow/tree/main/server/sources)，根据里面的文件名，在 `config/config.yaml` 文件中修改 `platforms` 配置：

```yaml
platforms:
  - id: "toutiao"
    name: "今日头条"
  - id: "baidu"  
    name: "百度热搜"
  - id: "wallstreetcn-hot"
    name: "华尔街见闻"
  # 添加更多平台...
```
</details>

<details>
<summary><strong>👉 Docker 部署</strong></summary>

### 🐳 Docker 部署

1. **克隆项目并进入目录**:
   ```bash
   git clone https://github.com/joyce677/TrendRadar.git
   cd TrendRadar
   ```

2. **配置文件**:
   - 修改 `config/config.yaml` 和 `config/frequency_words.txt`
   - **推送链接填写**，**设置推送定时**可通过 .env 进行配置

3. **启动服务**:
   ```bash
   cd docker
   docker-compose up -d
   ```

4. **管理服务**:
   ```bash
   # 查看运行状态
   docker exec -it trend-radar python manage.py status
   
   # 手动执行一次爬虫
   docker exec -it trend-radar python manage.py run
   
   # 查看实时日志
   docker exec -it trend-radar python manage.py logs
   
   # 显示当前配置
   docker exec -it trend-radar python manage.py config
   
   # 显示输出文件
   docker exec -it trend-radar python manage.py files
   
   # 重启定时服务
   docker exec -it trend-radar python manage.py restart
   
   # 显示帮助信息
   docker exec -it trend-radar python manage.py help
   ```
</details>

<details>
<summary><strong>👉 微信推送通知的折中方案</strong></summary>
<br>

> 由于该方案是基于企业微信的插件机制，推送样式也十分不同，所以相关实现我暂时不准备纳入当前项目

- fork 这位兄台的项目 https://github.com/jayzqj/TrendRadar
- 完成上方的企业微信推送设置 
- 按照下面图片操作
- 配置好后，手机上的企业微信 app 删除掉也没事

<img src="_image/wework.png"  title="github"/>

</details>

<details>
<summary><strong>👉 本项目流程图</strong></summary>

```mermaid
flowchart TD
    A[👤 用户开始] --> B[🍴 Fork 项目]
    B --> C[⚙️ 选择通知方式]
    
    C --> D1[📱 企业微信群机器人<br/>最简单快速]
    C --> D2[💬 飞书机器人<br/>群聊和私聊卡片]
    C --> D3[🔔 钉钉机器人<br/>]
    C --> D4[📟 Telegram Bot<br/>]
    
    D1 --> E[🔑 配置 GitHub Secrets<br/>按渠道填写机器人凭据]
    D2 --> E
    D3 --> E  
    D4 --> E
    
    E --> F[📝 编辑关键词配置<br/>config/frequency_words.txt<br/>添加你关心的词汇]
    F --> G[🎯 选择运行模式<br/>config/config.yaml<br/>daily/current/incremental]
    
    G --> H[✅ 配置完成]
    H --> I[🤖 系统根据设定时间自动运行]
    
    I --> J[📊 爬取各大平台热点]
    J --> K[🔍 根据关键词筛选]
    K --> P[生成热门新闻榜、当日数据和七日趋势]
    K --> L[📱 按配置推送到手机]
    
    P --> M[查看榜单或推送结果]
    L --> M
    M --> N{满意效果?}
    N -->|不满意| F
    N -->|满意| O[🎉 持续接收精准推送]
    
    style A fill:#e1f5fe
    style B fill:#f3e5f5
    style E fill:#fff3e0
    style F fill:#e8f5e8
    style G fill:#e8f5e8
    style L fill:#ffebee
    style O fill:#e8f5e8
```

</details>

[![Star History Chart](https://api.star-history.com/svg?repos=joyce677/TrendRadar&type=Date)](https://www.star-history.com/#joyce677/TrendRadar&Date)

## 微信赞赏

<p align="center">
  <a href="_image/wechat-support.jpg"><img src="_image/wechat-support.jpg" width="280" alt="Francis 的微信赞赏码，点击查看原图"></a>
  <br>
  感谢你对 TrendRadar 的支持！
</p>

## 📄 许可证

GPL-3.0 License

---

<div align="center">

**⭐ 如果这个工具对你有帮助，请给项目点个 Star 支持开发！**

[🔝 回到顶部](#trendradar)

</div>
