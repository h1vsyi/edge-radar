# Edge Radar · 端侧开源日报

[今日精选](https://rss.chenpinyi.tech/) · [往期归档](https://rss.chenpinyi.tech/#archive)

每天读 3–6 个端侧 AI 与智能硬件项目。用左右方向键翻期，用 `/` 检索。归档可以组合关键词、方向、芯片，分享链接保留筛选条件。日期、星标和硬件说明以收录时为准。

## 本地预览

使用 Python 3.9+ 标准库。发布端另需 Git，前端无需打包。

```sh
python3 -m pipeline.daily verify
python3 -m unittest discover -s tests -v
python3 -m http.server 8097 --bind 127.0.0.1 --directory docs
```

打开 [本地日报](http://127.0.0.1:8097/)。`python3 -m pipeline.daily discover` 可单独抽查真实候选，不调用模型、不写期刊。

## 每条推荐包含什么

每项正文分两段，共至少 145 个字符，分别讲工作原理和实际取舍。硬件要求、上手建议和补充看点单列。归档保持摘要，点击结果可定位到全文。

有合适的项目图时，采集程序从 README 中选取同仓库的 JPG、PNG 或静态 WebP，检查地址、尺寸及 2 MiB 大小限制。图片按需从 GitHub 加载，可以点开原图及出处。没有合格配图或图片失效时直接阅读文字。

## 发刊与补发

- 北京时间 07:00 由 [Termux 任务](scripts/HK1.md) 首发。07:45 [Actions](.github/workflows/digest.yml) 定时巡检，也可在 main 上手动运行。两端都用 `python3 -m pipeline.daily push`。main 上的内容推送只做测试与部署。
- 每次从远端 main 建临时工作树，先校验历史。当天已有合格期刊就跳过采编。新一期与索引、已发记录一起提交，推送冲突会重新读取远端后重试一次。部署任务重新检出 main，只上传 `docs/`。
- 选品轮换六组 GitHub 查询，按星数和增长速度初排。排除分叉、归档、无许可证信息、低代码量、教程与作业等。只用公开 README 片段，候选缓存在本机 SQLite，保留 21 天。可选 `GITHUB_TOKEN` 供 GitHub API 读取公开仓库。
- 配置模型后，每次尝试最多两次模型调用。先生成单项推荐，逐条对照已采集的 README 检查平台、型号、部分外设、数值与文案。通过三项以上才交给第二次调用，复核并编排成刊。机器检查无法保证语义完全准确，建议定期对照原仓库抽查。
- 当密钥缺失、候选不足或稿件未通过时，按顺序使用 [人工核过的整期储备](data/reserve.json)。已用稿无需删除。余量用 `verify` 查看，耗尽且无合格新稿时任务会报错，保留现站。
- `docs/data/issues/YYYY-MM-DD.json` 是正文源文件。`docs/data/index.json`、`archive.json` 和全历史 [去重表](data/published.json) 必须与正文逐条一致。按仓库全名忽略大小写去重。验证失败时先修复数据，再手动运行工作流。

## 模型配置

在 [Actions Secrets](https://github.com/h1vsyi/edge-radar/settings/secrets/actions) 设置 `LLM_API_KEY`。默认访问 `https://api.openai.com/v1`，模型为 `gpt-4.1-mini`。使用其他服务时同时配置 `LLM_BASE_URL` 和 `LLM_MODEL`，可放 Secrets 或 Variables。地址须为 HTTPS，服务需支持 OpenAI 兼容的 `/chat/completions` 与 JSON 对象响应。模型只接收候选项目信息、公开 README 片段和稿件。

使用 DeepSeek Flash 时把 `LLM_BASE_URL` 设为 `https://api.deepseek.com`，`LLM_MODEL` 设为 `deepseek-flash`。仅给该模型传递非思考模式开关。

盒子单独读取本地配置。要让首发和补发都能生成新稿，请在两端分别配置。若只配置 Actions，盒子仍会优先使用储备，直到储备用完。
