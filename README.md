# dsh-agnes-model

给 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness)（DSH）一键安装 Agnes AI 模型（默认 `agnes-3.0-flash`）作为默认对话模型的 DSH 技能。

## 一行安装（本 skill 自己）

```bash
git clone https://github.com/cuishuangshuang88-lab/dsh-agnes-model.git
ln -s "$(pwd)/dsh-agnes-model" ~/.dsh/skills/dsh-agnes-model
# 或
cp -r dsh-agnes-model ~/.dsh/skills/
```

DSH 的 skills 目录：
- macOS / Linux：`~/.dsh/skills/<name>/`
- Windows：`%USERPROFILE%\.dsh\skills\<name>\`

## 一行装模型

```bash
python3 ~/.dsh/skills/dsh-agnes-model/scripts/install-agnes.py   # 交互输入 key
```

## 参数 / 用法

```bash
# 交互输入 key（默认装到 desktop profile，模型 agnes-3.0-flash）
python3 ~/.dsh/skills/dsh-agnes-model/scripts/install-agnes.py

# 装到 web profile，用国内网关
python3 ~/.dsh/skills/dsh-agnes-model/scripts/install-agnes.py \
  --profile web --base-url https://api.agnes-ai.cn/v1

# 只装提供商，不动默认模型
python3 ~/.dsh/skills/dsh-agnes-model/scripts/install-agnes.py --no-default

# 校验当前路由 + 打真实网关
python3 ~/.dsh/skills/dsh-agnes-model/scripts/install-agnes.py --check

# 卸载
python3 ~/.dsh/skills/dsh-agnes-model/scripts/install-agnes.py --uninstall
```

## 它会改哪些文件

| 文件 | 动作 |
|---|---|
| `~/.dsh/profiles/<profile>/cordis.patch.yml` | upsert `llm-pi-ai` 条目（provider 路由 + 模型 catalog），upsert `agent-default-model` 条目（默认模型指向）；改前自动备份 `.bak-agnes-<ts>` |
| `~/.dsh/.credentials.yaml` | 写 `refs: <PROVIDER_ID 大写>_API_KEY: sk-...`（权限 600，仅本机当前用户可读） |

## 前置

- Python 3.8+（macOS / Linux / Windows 都自带或一行 `pip install`）
- 一把 Agnes API Key（[platform.agnes-ai.com](https://platform.agnes-ai.com) 注册；国内用 [platform.agnes-ai.cn](https://platform.agnes-ai.cn)）
- 网络能访问网关（国际 `apihub.agnes-ai.com` / 国内 `api.agnes-ai.cn`）

## 规格

| 项 | 值 |
|---|---|
| 上下文窗口 | 512K（524,288 token） |
| 最大输出 | 65,536 token（**填大必 400**，本脚本默认已填对） |
| 输入模态 | 文本 + 图像 URL |
| 协议 | OpenAI Chat Completions 兼容 |

详见 [references/agnes-models.md](references/agnes-models.md)。

## 卸载 / 回滚

```bash
python3 ~/.dsh/skills/dsh-agnes-model/scripts/install-agnes.py --uninstall
```

删掉 `llm-pi-ai` 条目，把 `agent-default-model` 指回 `deepseek-account/deepseek-flash`。
凭据记录保留在 `.credentials.yaml`（不主动删；想彻底清可手动删 `refs:` 段下那行）。

## 已知坑（2026-11 实测沉淀）

- DSH 自定义提供方**默认 maxTokens=128K**，Agnes 上限 65,536，不显式填就必 400 `max_tokens exceeds the limit of 65536`
- 在 DSH UI「第三方模型提供商」下拉里选 `amazon-bedrock` 填 Agnes 地址**不会报错但发消息 4xx**——必须走「自定义模型 API」标签页（对应本 skill 写的 `llm-pi-ai` 条目）
- Provider ID 保存后**不可编辑**，填错只能删整段重建
- `~/.dsh/.credentials.yaml` 里 `refs:` 段是**明文** key（权限 600），别同步云盘 / 发人
- 老会话不会自动切默认模型，要手动在模型选择器切，或开新会话
