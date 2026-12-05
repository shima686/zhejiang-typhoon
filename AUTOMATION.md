# 浙江台风网站 · 部署与运维说明

本项目是一个可自动更新的浙江省台风信息展示站：门户风格前端 + GitHub Actions 定时抓取台风路径与浙江城市天气 + GitHub Pages 发布 + 前端直读数据文件。

## 一、数据来源

| 数据 | 来源 | 更新频率 | 说明 |
|------|------|----------|------|
| 台风路径与强度 | 中央气象台台风网 `typhoon.nmc.cn` | 每小时 | 官方权威接口，免 Key，含历史实况与中央气象台预报路径 |
| 浙江 11 市天气 | Open-Meteo | 每 24 小时 | 免费免 Key，含实况、逐小时、7 日预报、AQI |
| 天气新闻 | 中国天气网 `news.weather.com.cn` | 每小时 | 仅引用标题与链接，不转载正文 |

> 免责声明：本站仅作信息展示与学习用途，不作为防灾减灾决策依据。台风预报存在不确定性，请以中央气象台和当地气象部门最新预警为准。

## 二、文件清单

| 文件 | 作用 |
|------|------|
| `index.html` | 门户风格前端：台风实况、路径地图、台风列表、路径表格、浙江天气、新闻、主题切换 |
| `scripts/fetch_typhoon.py` | 台风抓取脚本，解析中央气象台 JSONP 接口；无活跃台风时回退最近历史台风 |
| `scripts/fetch_weather.py` | 浙江 11 市天气抓取脚本（Open-Meteo 免 Key / 和风天气可选） |
| `scripts/fetch_news.py` | 新闻增量更新脚本 |
| `.github/workflows/fetch-typhoon.yml` | 台风工作流：每小时第 2 分钟触发 |
| `.github/workflows/fetch-weather.yml` | 天气工作流：每天北京时间 08:00 触发 |
| `.github/workflows/fetch-news.yml` | 新闻工作流：每小时第 5 分钟触发 |
| `data/typhoon.json` / `data/weather.json` | 数据文件，前端直读 |

三条工作流共用 `concurrency: weather-fetch` group，串行执行，避免同时写数据文件。

## 三、部署步骤

1. 打开 <https://github.com/new> 创建新仓库（建议 Public，**不要勾选初始化文件**）。
2. 在本目录执行：

```bash
git init
git add .
git commit -m "init: 浙江台风网站"
git branch -M main
git remote add origin https://github.com/<OWNER>/<REPO>.git
git push -u origin main
```

3. 修改 `index.html` 顶部的 `OWNER` / `REPO` / `BRANCH` 变量为你的仓库信息（脚手架已自动替换，若迁移仓库需再改）。

4. 开启 Actions 写权限：仓库 → **Settings** → **Actions** → **General** → **Workflow permissions** → **Read and write permissions** → 保存。

5. 开启 GitHub Pages：仓库 → **Settings** → **Pages** → Source 选 **Deploy from a branch** → Branch 选 `main`、Folder 选 **`/ (root)`** → 保存。

6. 约 1–2 分钟后访问 `https://<OWNER>.github.io/<REPO>/`。

## 四、验证运行

仓库 → **Actions** 标签页，分别手动触发三条工作流：

- 「抓取浙江台风数据（每小时）」→ 成功后 `data/typhoon.json` 的 `updated_at` 更新。
- 「抓取浙江天气数据（每天）」→ 成功后 `data/weather.json` 更新。
- 「抓取天气新闻（每小时）」→ 新闻无变化时会提示跳过提交（正常）。

页面刷新后应显示最新数据。GITHUB_TOKEN 提交不触发 Pages 重建，但前端通过 raw/CDN 直读数据，无需重建即可更新。

## 五、常见问题

- **页面显示「数据加载失败」？** 直接双击本地文件用 `file://` 打开会被浏览器拦截，必须通过 HTTP 服务（`python -m http.server`）或线上站点访问。
- **地图不显示路径？** 地图依赖腾讯地图 SDK；若网络受限，路径数据仍可在「路径详情」表格查看。
- **没有活跃台风时页面空白？** 脚本会自动展示最近一个历史台风，状态栏标注「当前无活跃台风，展示最近历史台风」。
- **推送被拒绝？** Actions 持续提交数据，先 `git pull --rebase origin main` 再 push。

## 六、地图合规说明

- 地图使用**腾讯地图 GL JS**，GCJ-02 坐标系，采用代理模式，前端不携带明文 Key。
- 未使用 Google Maps、Mapbox、OSM 海外瓦片等无资质来源。
- 台风路径数据来自中央气象台官方接口，领土表达符合国家标准。
