# Agnes 模型规格速查

来源：[Agnes 官方文档](https://agnes-ai.com/zh-Hans/docs/agnes-30-flash.md)（2026-11 抓取）+ 网关实测
（`GET /v1/models` / `POST /v1/chat/completions`，2026-11-29）。

| 模型 ID | 类型 | 上下文 | 最大输出 | 输入模态 | 备注 |
|---|---|---|---|---|---|
| `agnes-3.0-flash` | 文本（Agent 向） | 512K | 65,536 | 文本 + 图像 URL | 新一代 Agent 模型，支持 `/v1/chat/completions`、`/v1/responses`、`/v1/messages` 三端点 |
| `agnes-2.5-flash` | 文本 | 1M（未官方标注，按 DSH 默认 1M 填） | 未实测，保守填 32K | 文本 | 上一代通用 |
| `agnes-2.5-pro` | 文本 | 未实测 | 未实测 | 文本 | 推理向 |
| `agnes-2.5-pro-alpha` | 文本 | 同上 | 同上 | 文本 | alpha |
| `agnes-2.5-pro-beta` | 文本 | 同上 | 同上 | 文本 | beta |
| `agnes-2.5-pro-theta` | 文本 | 同上 | 同上 | 文本 | theta |
| `agnes-image-2.5-flash` | 图像生成 | — | — | 文本+图 | 出图（独立 endpoint `/v1/images/generations`） |
| `agnes-image-2.1-flash` | 图像生成 | — | — | 文本+图 | 出图 |
| `agnes-image-2.0-flash` | 图像生成 | — | — | 文本+图 | 出图（旧） |
| `agnes-video-2.5-flash` | 视频生成 | — | — | 文本+图+音 | 出视频（独立 endpoint） |
| `agnes-video-2.5` | 视频生成 | — | — | 同上 | 付费档 |

**网关清单（`/v1/models` 实测）**：

```
agnes-2.5-pro-alpha
agnes-2.5-flash
agnes-2.5-pro
agnes-2.5-pro-beta
agnes-3.0-flash
agnes-image-2.1-flash
agnes-image-2.0-flash
agnes-video-2.5-flash
agnes-video-2.5
agnes-image-2.5-flash
```

**国内 / 国际 Base URL**：

- 国际：`https://apihub.agnes-ai.com/v1`
- 国内：`https://api.agnes-ai.cn/v1`

两把网关都用同一把 API Key。

**官方刊例价（2026-11 天使用户免费）**：

| 项 | 刊例 | 天使体验价 |
|---|---|---|
| 输入（缓存命中） | ¥0.035 / 百万 tok | ¥0 |
| 输入 | ¥0.35 / 百万 tok | ¥0 |
| 输出 | ¥1.00 / 百万 tok | ¥0 |

## 填 DSH `cordis.patch.yml` 的字段对应

| Agnes 官方规格 | DSH 字段 | 填法 |
|---|---|---|
| 上下文 512K | `contextWindow` | `524288`（512 × 1024） |
| 最大输出 65,536 | `maxTokens` | `65536`（**正好卡在允许值，再大必 400**） |
| 输入模态 文本 + 图像 URL | `input` | `[text, image]` |
| 模型 ID | 模型条目 `id` | 网关 `/v1/models` 里那个 id，全小写 |

## 未实测 / 保守值说明

- `agnes-2.5-flash` / `pro` 系列的上下文与最大输出，官方文档没列，
  装之前建议先 `curl https://apihub.agnes-ai.com/v1/models/<id>`（会 404 但能确认模型在线），
  再按 DSH 默认 1M/128K 填，第一次跑挂了再按报错的 `exceeds the limit of N` 调小
- 出图 / 出视频模型走独立端点（`/v1/images/generations`、`/v1/videos/generations`），
  不是 chat completions，本 skill 只管文本对话，出图走 `media-tools` 技能
