---
name: jiuwen-probe-test
description: 在一台新机器上从零搭 jiuwenswarm + AgentArts 探针的端到端测试环境：装 jiuwenswarm → 下载并安装探针 → 注入 → 配置参数（全部占位，由用户当次提供）→ 启动 → 发一条消息 → 验证 trace / 指标上报。换机器、换 jiuwenswarm 版本，或需要一套可复制的接入步骤时使用。
---

# jiuwenswarm + AgentArts 探针：通用接入测试

目标：在一台干净的机器上把探针装进 jiuwenswarm，发一条真实消息，在 AgentArts 控制台看到 trace，并从 AOM 读回指标。

**所有 `<...>` 都是占位，由用户当次提供。凭证只进进程环境或宿主自己的 env 文件，不写进本文件、不进仓库、不打进日志。**

## 1. 参数

| 占位 | 含义 | 备注 |
|---|---|---|
| `<VENV_PATH>` | 宿主 venv 路径 | Python 3.11～3.13 |
| `<JIUWEN_SPEC>` | jiuwenswarm 版本 | 默认 `workswarm==0.2.11`（0.2.5 起包名改成 workswarm，import 名仍是 `jiuwenswarm`） |
| `<PROBE_VERSION>` | 探针版本 | 不带 `v`，如 `0.3.0a5` |
| `<APM_TOKEN>` | `apm_app_token` | trace 通道鉴权 |
| `<APM_ENDPOINT>` | `apm_exporter_endpoint` | 缺省 `https://apm-access.cn-southwest-2.myhuaweicloud.com` |
| `<AGENT_ID>` | `resource_id` | 控制台分配的 agent ID |
| `<AGENT_NAME>` | agent 显示名 | 可选，缺省用 `<AGENT_ID>` |
| `<AOM_ENDPOINT>` / `<AOM_ACCESS_CODE>` / `<AOM_PROM_ID>` | 指标通道 | 不给就只上报 trace |
| `<PROJECT_ID>` | project id | AOM 控制台 URL 里的那个 |
| `<API_BASE>` / `<API_KEY>` / `<MODEL_NAME>` | 宿主 LLM | 写进宿主的 `~/.jiuwenswarm/config/.env` |

## 2. 前置检查

```bash
<VENV_PATH>/bin/python -V
<VENV_PATH>/bin/python -c "import openjiuwen.extensions.observability.setup, openjiuwen.harness.observability; print('openjiuwen ok')"
```

第二条报 ImportError 的 jiuwenswarm 版本不能用：单 agent 链路不会调 `init_observability`，探针不会被触发。已知的例子：`jiuwenswarm==0.2.3`（依赖 openjiuwen 0.1.16）、`0.2.4b3.post3`（依赖 openjiuwen 0.1.10.post4）。

端口：web 5173、agentserver 18092、gateway 19000 / 19001。

## 3. 步骤

**(1) 装 jiuwenswarm**

```bash
uv venv --python 3.11 <VENV_PATH>
uv pip install --python <VENV_PATH>/bin/python "<JIUWEN_SPEC>"
```

**(2) 下载并安装探针**（三选一）

```bash
# a. PyPI
<VENV_PATH>/bin/python -m pip install agentarts_instrumentation_openjiuwen==<PROBE_VERSION>

# b. GitHub Release 的 wheel（测某个已发布的版本）
<VENV_PATH>/bin/python -m pip install --no-deps \
  https://github.com/huaweicloud/agentarts-instrumentation-python/releases/download/v<PROBE_VERSION>/agentarts_instrumentation_openjiuwen-<PROBE_VERSION>-py3-none-any.whl

# c. 从仓库分支构建（需要先 clone 仓库）
cd <REPO> && uv build openjiuwen --wheel
<VENV_PATH>/bin/python -m pip install --no-deps <REPO>/dist/agentarts_instrumentation_openjiuwen-<PROBE_VERSION>-py3-none-any.whl
```

`--no-deps`：保留宿主自己解析的 opentelemetry 版本，不让探针把宿主的 otel 换掉。装完确认：

```bash
<VENV_PATH>/bin/python -c "import agentarts_instrumentation.openjiuwen; print('sdk ok')"
```

**(3) 注入**（幂等）

```bash
<VENV_PATH>/bin/agentarts-instrumentation-inject
```

输出 `installed: .../agentarts_instrumentation_openjiuwen_inject.pth` 即成功。此后任意 Python 进程启动打印 `skip: missing ...` 属预期：凭证还没配。

**(4) 配置探针参数**（在启动宿主之前生效）

```bash
# trace 通道
export agentarts_agentops_apm_token=<APM_TOKEN>
export agentarts_agentops_apm_exporter_endpoint=<APM_ENDPOINT>
export agent_resource_id=<AGENT_ID>
export agentarts_agent_name=<AGENT_NAME>
export agentarts_agentops_otel_agent_apm_enable=true
# 指标通道（可选）
export agentarts_agentops_aom_exporter_endpoint=<AOM_ENDPOINT>
export agentarts_agentops_aom_access_code=<AOM_ACCESS_CODE>
export agentarts_agentops_aom_prometheus_id=<AOM_PROM_ID>
export agentarts_project_id=<PROJECT_ID>
# 内容采集
export OTEL_LOG_MESSAGES=true      # true 上报 LLM 输入/输出正文
```

可选的公共 label：`resource_type`、`agent_domain_id`、`agentarts_user_id`、`AGENTARTS_AGENT_PROJECT_ID`、`AGENT_VERSION`、`AGENTARTS_WORKSPACE_ID`、`AGENTARTS_USER_ID`、`AGENTARTS_CHANNEL_ID`；日志 trace id 列开关 `agentarts_log_trace_id_enable`。

不想用环境变量时：把上面这些写进宿主的 `~/.jiuwenswarm/config/.env`（探针默认会读），或用 `agentarts_env_file` 指到别的文件。

宿主观测段：`~/.jiuwenswarm/config/config.yaml` 里 `agent_observability.enabled: true`（新版本是 `observability` 段）。

**(5) 配置 LLM**：`~/.jiuwenswarm/config/.env` 前三行 `API_BASE` / `API_KEY` / `MODEL_NAME`，存成 UTF-8 无 BOM，否则第一行解析不到。

**(6) 启动**（凭证在进程环境里，子进程继承）

```bash
<VENV_PATH>/bin/jiuwenswarm-start all        # 或 python -m jiuwenswarm.start_services all；app = 不带 Web UI
```

Windows 上 venv 的 `python.exe` 写不了用户目录（报 `Permission denied` 或卡住）：改用 base interpreter，并用 `PYTHONPATH` 挂一个两行的 `sitecustomize.py` 把 venv 的 site-packages 加成 site 目录，`.pth` 照常生效。

```python
# <shim>/sitecustomize.py
import site
site.addsitedir(r"<VENV_PATH>\Lib\site-packages")
```

```bash
PYTHONPATH="<shim>;<HOST_DIR>" <base python> -m jiuwenswarm.start_services all
```

**(7) 发一条消息**

- workswarm ≥ 0.2.5：走 WebSocket `ws://127.0.0.1:19000/ws`，用 `scripts/jiuwen_ws_chat.py`（`connection.status` → `session.create` → `chat.send`）。用宿主 venv 的 python 跑（它带 `websockets`）。
- 更早的版本：走 Web HTTP `http://127.0.0.1:19002`，用 `scripts/jiuwen_chat.py`。
- 或者直接开 Web UI `http://localhost:5173`。

**(8) 验证（四步）**

1. 端口在监听。
2. 启动日志有 `[agentarts-instrumentation-inject] AgentArts span exporter injection armed`。
3. 发一条消息；日志有 `trace channel enabled`（配了指标变量时还有 `metrics channel enabled`），没有导出失败。
4. 约 1 分钟后 AgentArts 控制台「调用链分析」可见新 trace。指标用 `scripts/aom_readback.py` 读回：

```bash
AOM_PROM_BASE=https://aom.<region>.myhuaweicloud.com/v1/<PROJECT_ID>/<AOM_PROM_ID> \
AOM_TOKEN=<AOM_ACCESS_CODE> AOM_RESOURCE_ID=<AGENT_ID> \
python scripts/aom_readback.py
```

等第一个 60 秒窗口过去再查；脚本每个指标只打印前 6 条 series，新会话可能不在里面，按 `conversation_id` 单独查更准。

**(9) 停止**：Ctrl+C，或结束 `python -m jiuwenswarm.*`。app 进程结束后它拉起的 agentserver / gateway 可能还活着，单独确认已退出。

## 4. 约束

- 不改业务代码，只在 venv 的 site-packages 里多一个 `.pth`。
- 只用 `agentarts-instrumentation-inject` 注入，不要叠加宿主原生 OTLP 上报（两份导出会重复上报）。
- 注入必须 fail-open：缺凭证或 import 失败只打 stderr 警告，不阻断服务启动。
- 凭证只进进程环境、systemd EnvironmentFile 或宿主自己的 `.env`，不提交仓库、不输出到日志。

## 5. 已知事项

- **首次启动前备份 `~/.jiuwenswarm/config/config.yaml`**：jiuwenswarm 会迁移配置，只保留 `permissions` + `version`，`models.defaults`（模型配置）等覆盖项会丢，要从备份恢复。
- 启动时会跑一个预热会话，它的 AGENT / LLM / STEP 调用也计入指标。
- trace 导出到 APM 偶发 `UNAVAILABLE` / `DEADLINE_EXCEEDED`，重试后恢复。
- 打包的桌面应用装不了探针：没有 `python.exe` / `site-packages`，`.pth` 不被处理。

## 6. 汇报结构

① 环境检查结果；② 新增 / 修改文件清单；③ 生效配置（凭证打码）；④ 四层验证证据（SDK 可导入、注入 armed、宿主产 span、控制台可见）；⑤ 复现命令；⑥ 遗留问题。
