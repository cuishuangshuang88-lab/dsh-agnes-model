#!/usr/bin/env python3
"""给 DSH（DeepSeek Harness）一键安装 Agnes 模型为默认对话模型。

只做一件事：把 Agnes 网关配成 DSH 自定义提供商，并指向 agent-default-model。
仅依赖 Python 3.8+ 标准库 + curl（macOS / Linux 自带；Windows 需手动装 curl）。

用法：
  python3 install-agnes.py                          # 交互输入 key，装到 desktop profile
  python3 install-agnes.py --profile web            # 装到 web profile
  python3 install-agnes.py --key-file /path/key.txt # 不交互读 key（不落盘到 DSH 以外）
  python3 install-agnes.py --check                  # 只校验：打印路由 + 打网关 /v1/models + 打 chat 1 token
  python3 install-agnes.py --uninstall              # 删掉 llm-pi-ai 条目，agent-default-model 指回 DeepSeek

安装动作（原子）：
  1. 备份 ~/.dsh/profiles/<profile>/cordis.patch.yml → .bak-<ts>
  2. 追加 / 覆盖 llm-pi-ai 条目（providers.<id> + models 含 contextWindow / maxTokens / input）
  3. 写 ~/.dsh/.credentials.yaml 的 refs: <ID>_API_KEY: <key>（权限 600，仅本机当前用户可读）
  4. 把 agent-default-model 条目的 provider / model 指到新路由
  5. 打印下一步（重启 App / 模型选择器切模型）

校验动作（--check）：
  - 打印当前 profile 的 provider 路由（provider / model / baseURL / contextWindow / maxTokens / input）
  - 用存储的 key 打 GET /v1/models（确认网关可达）
  - 打 POST /v1/chat/completions（max_tokens=1，确认协议通）
  任何一项挂，给出精确的修路提示（key 错 / 模型 id 错 / 网关不可达）

卸载动作（--uninstall）：
  - 删掉 llm-pi-ai 条目（保留 agent-default-model 指向，但 provider 指回 deepseek-account / model 指回 deepseek-flash）
  - 凭据记录保留在 .credentials.yaml（不主动删，避免破坏其他引用）
"""

import argparse
import json
import os
import re
import stat
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

DSH_HOME = Path(os.environ.get("DSH_HOME", str(Path.home() / ".dsh")))
CRED_FILE = DSH_HOME / ".credentials.yaml"

DEFAULTS = dict(
    provider_id="agnes",
    model="agnes-3.0-flash",
    base_url="https://apihub.agnes-ai.com/v1",
    context_window=524288,  # 512K
    max_tokens=65536,
    input_modalities=["text", "image"],
    display_name="",
)

AGENT_DEFAULT_ENTRY = (
    "- id: agent-default-model\n"
    '  name: "@deepseek-ai/dsh-agent-default-model"\n'
    "  config:\n"
    "    provider: deepseek-account\n"
    "    model: deepseek-flash\n"
)

LLM_PI_AI_HEADER = (
    "- id: llm-pi-ai\n"
    '  name: "@deepseek-ai/dsh-llm-pi-ai"\n'
    "  config:\n"
    "    providers:\n"
)


def _profile_path(profile: str) -> Path:
    p = DSH_HOME / "profiles" / profile / "cordis.patch.yml"
    if not p.exists():
        sys.exit(f"[dsh-agnes] 找不到 {p}；用 --profile 指定其他 profile 名（desktop / web / ...）")
    return p


def _cred_ref_name(provider_id: str) -> str:
    # DSH deriveKeyRef(provider):
    #   provider.toUpperCase().replace(/[^A-Z0-9]+/g, "_") + "_API_KEY"
    return re.sub(r"[^A-Z0-9]+", "_", provider_id.upper()) + "_API_KEY"


def _ts() -> str:
    return time.strftime("%Y%m%d-%H%M%S", time.localtime())


def _backup(path: Path) -> Path:
    bak = path.with_suffix(f".{path.suffix}.bak-agnes-{_ts()}")
    bak.write_bytes(path.read_bytes())
    print(f"[dsh-agnes] 备份 → {bak}")
    return bak


def _read_key(args) -> str:
    if args.key_file:
        return Path(args.key_file).read_text().strip()
    if os.environ.get("AGNES_API_KEY"):
        return os.environ["AGNES_API_KEY"].strip()
    if args.key:
        return args.key.strip()
    try:
        import getpass
        k = getpass.getpass("Agnes API key（sk- 开头，输入不回显）: ")
    except (ImportError, EOFError):
        k = input("Agnes API key: ").strip()
    if not k:
        sys.exit("[dsh-agnes] 没有提供 key；用 --key / --key-file / AGNES_API_KEY 任一")
    return k


def _write_cred(ref: str, key: str) -> None:
    CRED_FILE.parent.mkdir(parents=True, exist_ok=True)
    text = CRED_FILE.read_text() if CRED_FILE.exists() else "version: 1\nrecords:\nrefs:\n"
    # 在 refs: 段下插入 / 覆盖
    pattern = re.compile(rf"(?m)^refs:.*$")
    m = pattern.search(text)
    if not m:
        text += "\nrefs:\n"
        m = pattern.search(text)
    line = f"  {ref}: {key}\n"
    # 移除旧行
    text = re.sub(rf"(?m)^  {re.escape(ref)}:.*\n", "", text)
    # 插在 refs: 行后
    refs_line_end = m.end()
    text = text[:refs_line_end] + "\n" + line + text[refs_line_end:]
    CRED_FILE.write_text(text)
    os.chmod(CRED_FILE, 0o600)
    print(f"[dsh-agnes] 凭据写入 {CRED_FILE}（{ref}，权限 600）")


def _render_llm_pi_ai(args, key_ref: str) -> str:
    inputs = "\n".join(f"              - {m}" for m in args.input_modalities)
    return (
        LLM_PI_AI_HEADER
        + f"      {args.provider_id}:\n"
        + (f"        displayName: {args.display_name}\n" if args.display_name else "")
        + f"        apiKeyEnv: {key_ref}\n"
        + "        api: openai-completions\n"
        + f"        baseURL: {args.base_url}\n"
        + "        models:\n"
        + f"          - id: {args.model}\n"
        + (f"            name: {args.model}\n" if not args.display_name else f"            name: {args.display_name}\n")
        + f"            contextWindow: {args.context_window}\n"
        + f"            maxTokens: {args.max_tokens}\n"
        + "            input:\n"
        + inputs + "\n"
    )


def _render_agent_default(args) -> str:
    return (
        "- id: agent-default-model\n"
        '  name: "@deepseek-ai/dsh-agent-default-model"\n'
        "  config:\n"
        + f"    provider: {args.provider_id}\n"
        + f"    model: {args.model}\n"
    )


def _upsert_entry(text: str, entry_yaml: str, marker_id: str) -> str:
    """在 YAML 列表里按 `- id: <marker_id>` upsert 一个条目。"""
    # 找整个条目块：从 `- id: marker` 到下一个 `- id:` 或 EOF
    start_re = re.compile(rf"(?m)^- id: {re.escape(marker_id)}\n")
    m = start_re.search(text)
    if m:
        # 找下一条目或 EOF
        rest = text[m.end():]
        next_entry = re.search(r"(?m)^- id: ", rest)
        end = m.end() + next_entry.start() if next_entry else len(text)
        text = text[:m.start()] + entry_yaml + text[end:]
        return text
    # 追加到末尾（保证前面以换行结尾）
    if not text.endswith("\n"):
        text += "\n"
    return text + entry_yaml


def install(args) -> None:
    patch = _profile_path(args.profile)
    _backup(patch)
    text = patch.read_text()

    key_ref = _cred_ref_name(args.provider_id)
    key = _read_key(args)
    _write_cred(key_ref, key)

    text = _upsert_entry(text, _render_llm_pi_ai(args, key_ref), "llm-pi-ai")
    if not args.no_default:
        text = _upsert_entry(text, _render_agent_default(args), "agent-default-model")
    else:
        print(f"[dsh-agnes] --no-default：不碰 agent-default-model（保留 {patch.name} 现有条目）")
    patch.write_text(text)
    print(f"[dsh-agnes] 已写入 {patch}")
    print(f"[dsh-agnes] Provider ID = {args.provider_id}，模型 = {args.model}")
    print(f"[dsh-agnes] 下一步：重启 DSH App（或新开会话），在模型选择器里挑 {args.model}")
    if args.no_default:
        print(f"[dsh-agnes] 默认模型未改，仍用 {patch.name} 里 agent-default-model 条目指的那个")


def uninstall(args) -> None:
    patch = _profile_path(args.profile)
    _backup(patch)
    text = patch.read_text()
    # 删 llm-pi-ai 条目块
    start_re = re.compile(r"(?m)^- id: llm-pi-ai\n.*?(?=^- id: |\Z)")
    text = start_re.sub("", text, count=1)
    # agent-default-model 指回 DeepSeek
    text = _upsert_entry(text, AGENT_DEFAULT_ENTRY, "agent-default-model")
    patch.write_text(text)
    print(f"[dsh-agnes] 已移除 llm-pi-ai 条目，agent-default-model 指回 deepseek-account/deepseek-flash")
    print(f"[dsh-agnes] 凭据记录保留在 {CRED_FILE}（不主动删；需要可手动清 refs 段）")


def _print_route(args) -> dict:
    patch = _profile_path(args.profile)
    text = patch.read_text()
    # 兼容：用户可能把 provider 路由 id 起成别的名字（如 agent-default-model）
    # 此时也找 llm-pi-ai 下第一个 provider 块
    m = re.search(rf"(?ms)^- id: llm-pi-ai\n.*?providers:\n(  +{re.escape(args.provider_id)}:)", text)
    m = re.search(
        rf"(?ms)^- id: llm-pi-ai\n.*?providers:\n  +{re.escape(args.provider_id)}:\n.*?(?=^- id: |\Z)",
        text
    )
    if not m:
        print(f"[dsh-agnes] {patch} 里没找到 provider={args.provider_id}；先跑 install")
        return {}
    block = m.group(0)
    def pick(key):
        mm = re.search(rf"(?m)^\s+{key}:\s*(\S.*)$", block)
        return mm.group(1).strip() if mm else None
    route = dict(
        provider=args.provider_id,
        model=pick("id") or args.model,
        baseURL=pick("baseURL"),
        api=pick("api"),
        apiKeyEnv=pick("apiKeyEnv"),
    )
    print(f"[dsh-agnes] 当前路由：{route}")
    return route


def _probe_gateway(args, key: str) -> bool:
    import urllib.error  # 局部 import，避免顶层未用告警
    base = args.base_url.rstrip("/")
    models_url = f"{base}/models"
    chat_url = f"{base}/chat/completions"
    ok = True
    # /v1/models
    req = urllib.request.Request(models_url, headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read().decode()
            ids = [m.get("id") for m in json.loads(body).get("data", [])]
            print(f"[dsh-agnes] GET {models_url} → 200，{len(ids)} 个模型")
            if args.model in ids:
                print(f"[dsh-agnes] 模型 {args.model} 在网关清单里")
            else:
                print(f"[dsh-agnes] ⚠ 模型 {args.model} 不在网关清单：{ids}")
                ok = False
    except Exception as e:
        print(f"[dsh-agnes] ✗ GET {models_url} 失败：{e}")
        print(f"[dsh-agnes]   修路：检查 base_url / 网络 / 是否要换国内 {args.base_url.replace('apihub.agnes-ai.com','api.agnes-ai.cn')}")
        return False
    # chat 1 token
    payload = json.dumps({
        "model": args.model,
        "messages": [{"role": "user", "content": "hi"}],
        "max_tokens": 1,
        "stream": False,
    }).encode()
    req2 = urllib.request.Request(
        chat_url,
        data=payload,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req2, timeout=30) as r:
            print(f"[dsh-agnes] POST {chat_url} → 200")
    except urllib.error.HTTPError as e:
        err = e.read().decode(errors="replace")
        print(f"[dsh-agnes] ✗ POST {chat_url} → HTTP {e.code}")
        print(f"[dsh-agnes]   报错：{err[:400]}")
        if "max_tokens exceeds" in err:
            print(f"[dsh-agnes]   修路：DSH 里 maxTokens 填大了；改成 {args.max_tokens}（Agnes 上限）")
        elif "invalid_api_key" in err or "unauthorized" in err.lower():
            print(f"[dsh-agnes]   修路：key 不对；重新 --key 装一遍")
        elif "model_not_found" in err or "does not exist" in err:
            print(f"[dsh-agnes]   修路：模型 id 错；改 --model 为网关 /v1/models 里的 id")
        else:
            print(f"[dsh-agnes]   修路：检查 base_url / 模型 id / 网络")
        ok = False
    except Exception as e:
        print(f"[dsh-agnes] ✗ POST {chat_url} 失败：{e}")
        ok = False
    return ok


def check(args) -> None:
    _print_route(args)
    # 从 .credentials.yaml 读 key
    text = CRED_FILE.read_text() if CRED_FILE.exists() else ""
    ref = _cred_ref_name(args.provider_id)
    m = re.search(rf"(?m)^  {re.escape(ref)}:\s*(\S+)", text)
    if not m:
        print(f"[dsh-agnes] {CRED_FILE} 里没有 {ref}；先跑 install（写凭据）")
        return
    key = m.group(1).strip()
    if not _probe_gateway(args, key):
        sys.exit(1)
    print(f"[dsh-agnes] ✓ 网关可达、协议通，{args.model} 可直接用")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", default="desktop", help="DSH profile 名（desktop / web / ...）")
    ap.add_argument("--provider-id", default=DEFAULTS["provider_id"], help="DSH 路由 key（小写字母开头）")
    ap.add_argument("--model", default=DEFAULTS["model"], help="模型 id（必须网关 /v1/models 里有的）")
    ap.add_argument("--base-url", default=DEFAULTS["base_url"], help="网关 base URL")
    ap.add_argument("--context-window", type=int, default=DEFAULTS["context_window"])
    ap.add_argument("--max-tokens", type=int, default=DEFAULTS["max_tokens"],
                    help="DSH 默认 128K，Agnes 上限 65536；填大必 400")
    ap.add_argument("--input", default=",".join(DEFAULTS["input_modalities"]),
                    help="输入模态，逗号分隔：text / image")
    ap.add_argument("--display-name", default="")
    ap.add_argument("--key", help="直接传 key（不落日志）")
    ap.add_argument("--key-file", help="从文件读 key")
    ap.add_argument("--no-default", action="store_true",
                    help="只装提供商，不碰 agent-default-model（保留现有默认模型）")
    ap.add_argument("--check", action="store_true", help="只校验，不改文件")
    ap.add_argument("--uninstall", action="store_true", help="删 llm-pi-ai，agent-default-model 指回 DeepSeek")
    args = ap.parse_args()
    args.input_modalities = [x.strip() for x in args.input.split(",") if x.strip()]

    if args.uninstall:
        uninstall(args)
    elif args.check:
        check(args)
    else:
        install(args)


if __name__ == "__main__":
    main()
