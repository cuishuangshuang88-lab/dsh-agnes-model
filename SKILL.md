---
name: dsh-agnes-model
description: 一键安装 Agnes 模型到 DSH（DeepSeek Harness）。把 apihub.agnes-ai.com 网关的任意 agnes 模型（默认 agnes-3.0-flash）配成自定义提供商并设为默认对话模型。当用户说「给 DSH 装 Agnes 模型」「接 Agnes 网关」「用 agnes-3.0-flash 当默认」「切到 Agnes AI」时使用。
---

# 给 DSH 装 Agnes 模型（快速安装）

让任何 DSH 实例（Mac / Linux / Windows）在 1 分钟内接入 Agnes AI 网关，
把 Agnes 模型设为默认对话模型。**一条命令搞定**，脚本自动备份、改
cordis.patch.yml、写密钥，不需要手点 UI。

## 安装本 skill（其他 DSH 用户）

```bash
# 软链（推荐，更新跟 GitHub 走）
ln -s "$(pwd)" ~/.dsh/skills/dsh-agnes-model
# 或拷进去
cp -r dsh-agnes-model ~/.dsh/skills/
```

DSH skills 目录：macOS/Linux `~/.dsh/skills/<name>/`；Windows `%USERPROFILE%\.dsh\skills\<name>\`。

## 什么时候用

- 新机器装好 DSH，想直接用 Agnes（agnes-3.0-flash 或 2.5 / 2.0 系列）
- 已有 DSH 但默认还是 DeepSeek，想切到 Agnes
- 想批量给多个 profile（desktop / web）装同一套 Agnes 路由

## 一条命令

```bash
python3 ~/.dsh/skills/dsh-agnes-model/scripts/install-agnes.py
```

脚本会：
1. 在 `~/.dsh/profiles/<profile>/` 找 `cordis.patch.yml`（默认 desktop，可用 `--profile` 切）
2. 备份一份 `.bak-<时间戳>`
3. 追加 `llm-pi-ai` 条目（provider 路由 + 模型 catalog）
4. 在 `~/.dsh/.credentials.yaml` 写 `refs: AGNES_API_KEY: <sk-...>`（明文，权限 600）
5. 把 `agent-default-model` 条目的 `provider / model` 指到新路由
6. 打印下一步（重启 App / 模型选择器切模型）

参数：

| 参数 | 默认 | 说明 |
|---|---|---|
| `--profile` | `desktop` | 目标 profile 名（`desktop` / `web` / 自定义） |
| `--provider-id` | `agnes` | DSH 里 provider 路由的 key（合法小写名；会派生 `AGNES_API_KEY` 凭据） |
| `--model` | `agnes-3.0-flash` | 模型 id，必须是 Agnes 网关实际支持的（`/v1/models` 可查） |
| `--base-url` | `https://apihub.agnes-ai.com/v1` | 网关地址；国内也可 `https://api.agnes-ai.cn/v1` |
| `--context-window` | `524288` | 模型上下文窗口（512K，Agnes 官方规格） |
| `--max-tokens` | `65536` | 最大输出（Agnes 官方上限，**填大必 400**） |
| `--input` | `text,image` | 输入模态，逗号分隔（Agnes 3.0 flash 支持 image） |
| `--key` | 交互输入 | 也可 `--key-file <path>` 或环境变量 `AGNES_API_KEY` 读取，不落盘 |
| `--no-default` | off | 只装提供商，不改默认模型 |

## 为什么不必须走 UI

DSH 的「自定义模型 API」表单能完成同样事，但：
- 要手动抄 API 地址、协议、模型 ID
- 表单不填 `contextWindow / maxTokens` 时，DSH 用内置默认 `1,000,000 / 128,000`，
  而 Agnes 网关只认 `≤ 65,536`，每个请求都会 400 `max_tokens exceeds the limit of 65536`
- 脚本直接写进 `cordis.patch.yml`，数值可控，重启 App 后必然生效

## 装完怎么用

1. **重启 DSH**（配置文件是热加载，但默认模型条目是进程级单例，重启最稳）
2. 模型选择器（输入框下方）应能看到 `agnes` 提供方下的 `agnes-3.0-flash`
3. 新会话自动用默认模型；老会话手动切

## 验证

```bash
python3 ~/.dsh/skills/dsh-agnes-model/scripts/install-agnes.py --check
```

- 打印当前 profile 的 provider 路由
- 用 key 打 `GET /v1/models`，确认网关可达
- 打 `POST /v1/chat/completions`（`max_tokens=1`），确认协议通
- 任何一项挂，给出精确的修路（key 错 / 模型 id 错 / 网关不可达）

## 卸载 / 回滚

```bash
python3 ~/.dsh/skills/dsh-agnes-model/scripts/install-agnes.py --uninstall
```

把 `llm-pi-ai` 条目从 patch 文件删掉，`agent-default-model` 指回 `deepseek-account/deepseek-flash`，
凭据记录保留在 `.credentials.yaml`（不主动删，避免破坏其他引用）。

## 已知坑（来自 2026-11-29 实测）

| 坑 | 现象 | 解法 |
|---|---|---|
| DSH 默认 maxTokens=128K | 每个请求 400 `max_tokens exceeds the limit of 65536` | 显式填 `maxTokens: 65536`（本脚本默认已填） |
| amazon-bedrock 协议 | 选 Bedrock 填 Agnes 地址，保存不报错但发消息 4xx | 必须走「自定义模型 API」/ `llm-pi-ai` 条目 |
| Provider ID 保存后不可改 | 填错名字想改 | 只能删整段重建（脚本 `--uninstall` + 重新装） |
| 密钥明文落盘 | `~/.dsh/.credentials.yaml` 的 `refs:` 段 | 权限 600，仅本机当前用户可读；别同步云盘 |
| 老会话不会自动切 | 切完默认模型老会话还用旧的 | 手动在模型选择器切，或开新会话 |

## 文件清单

| 文件 | 作用 |
|---|---|
| `SKILL.md` | 本文件 |
| `scripts/install-agnes.py` | 安装 / 校验 / 卸载脚本（仅 Python 标准库 + `curl`） |
| `references/agnes-models.md` | Agnes 模型规格速查表（上下文 / 输出 / 输入模态） |

## 参考

- Agnes 官方文档：[agnes-ai.com/docs](https://agnes-ai.com/zh-Hans/docs/agnes-30-flash.md)
- DSH 自定义提供商文档：`@deepseek-ai/dsh-llm-pi-ai` README（asar 内）
- 配置目录：`@deepseek-ai/dsh-agent-default-model` README（asar 内）
