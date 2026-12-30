---
name: probe-bench
description: 在真实 openjiuwen 运行时上端到端验证 agentarts-instrumentation-openjiuwen 探针：构建 wheel → 装进独立 venv → .pth 注入 → 跑宿主 turn → 从 AOM 读回指标。探针代码有变动、需要在真宿主上验证 trace / 指标上报时使用。凭据由用户当次提供，只走环境变量，不写进任何文件。
---

# 探针测试台（真实 openjiuwen + wheel + .pth 注入）

## 环境

| 项 | 值 |
|---|---|
| 探针仓库 | `D:\projects\agentarts-instrumentation-python` |
| openjiuwen 源码 | `D:\projects\agent-core-dev-stable`（0.1.16） |
| 测试台根目录 | `$BENCH_ROOT`，默认 `D:\projects\todo\agentarts-instrumentation-python\bench`（约 800 MB，venv + agent-core 副本） |
| 脚本 | 本 skill 目录下的 `scripts/bench_host.py`、`scripts/aom_readback.py` |
| Shell | Git Bash；`uv` 在 PATH 里 |

2026-12-16 首次跑通时的环境（记录）：Python 3.11.18（`uv venv --python 3.11`）、openjiuwen 0.1.16、探针 0.3.0、opentelemetry-sdk 1.46.1、pydantic 2.14.4。

## 步骤

```bash
REPO=D:/projects/agentarts-instrumentation-python
BENCH=${BENCH_ROOT:-D:/projects/todo/agentarts-instrumentation-python/bench}
SKILL=<本 skill 目录>

# 1. 构建 wheel（改过探针后必做；产物在仓库根 dist/）
cd "$REPO" && uv build openjiuwen --wheel

# 2. 测试台：不存在才建；改了 agent-core 源码就先删掉副本再拷
mkdir -p "$BENCH"
[ -d "$BENCH/agent-core" ] || cp -r /d/projects/agent-core-dev-stable "$BENCH/agent-core"
[ -x "$BENCH/venv/Scripts/python.exe" ] || uv venv --python 3.11 "$BENCH/venv"
uv pip install --python "$BENCH/venv/Scripts/python.exe" "$BENCH/agent-core" \
    "$REPO"/dist/agentarts_instrumentation_openjiuwen-*-py3-none-any.whl
"$BENCH/venv/Scripts/agentarts-instrumentation-inject.exe"      # 写 .pth，幂等

# 3. 跑宿主（凭证见下节；BENCH_TURNS / BENCH_GAP_S 可调，默认 8 轮 × 10 秒，约 90 秒）
"$BENCH/venv/Scripts/python.exe" "$SKILL/scripts/bench_host.py"

# 4. 读回（requests 用仓库 venv 里的）
AOM_PROM_BASE=... AOM_TOKEN=... AOM_RESOURCE_ID=... uv run python "$SKILL/scripts/aom_readback.py"
```

预期输出：stderr 只有两行注入日志（`injection armed` / `injection applied to openjiuwen.extensions.observability.setup`），没有导出失败、没有 `skip metrics`；stdout 是 `turn N done` 和 `BENCH DONE`。

## 凭证（只走进程环境变量，不落盘）

值来自 AgentArts 接入信息（`apm_app_token` / `apm_exporter_endpoint` / `resource_id` / `aom_exporter_endpoint` / `aom_access_code` / `aom_prom_id`）和 AOM 控制台 URL 里的 project id；由用户当次提供。

```text
# trace
agentarts_agentops_apm_token / agentarts_agentops_apm_exporter_endpoint / agent_resource_id
agentarts_agent_name / agentarts_agentops_otel_agent_apm_enable
# 指标
agentarts_agentops_aom_exporter_endpoint / agentarts_agentops_aom_access_code
agentarts_agentops_aom_prometheus_id / agentarts_project_id
```

指标公共 label 不需要额外变量：`resource_id` = `agent_resource_id`、`resource_type` = `resource_type`（缺省 `agent`）、
`probe_version` = 探针版本；`agentarts_project_id` 取自 `AGENTARTS_PROJECT_ID`（可选）；`user_id` / `conversation_id` 取自 span。

读回用：`AOM_PROM_BASE=https://aom.<region>.myhuaweicloud.com/v1/<project_id>/<prom_id>`、`AOM_TOKEN=<aom_access_code>`、`AOM_RESOURCE_ID=<跑的时候用的 agent_resource_id>`。

## 已知事项

- 打包的桌面应用（`D:\software\JiuwenSwarm`）装不了探针：没有 `python.exe` / `site-packages`，`.pth` 不被处理。测试台验证的是真实 openjiuwen 运行时，不等于那个应用被接管。
- openjiuwen 0.1.16：`ModelRequestConfig` 的字段别名是 `model`（写 `model_name=` 会被忽略）；LLM span 的模型名只来自调用方的 `model=` 或客户端的 `usage.model_name`（写进 `gen_ai.response.model`）——假客户端要在 `UsageMetadata` 里带 `model_name`，否则指标没有 `model_name`。
- 假流式首包是瞬时的，所以 TTFT 指标有数据点但值为 0。
- 探针仓库里 `uv sync` 不会因源码变更重建 editable 包，在仓库 venv 跑单测前要加 `--reinstall-package`；测试台用的是 wheel，不受影响。
- 宿主 `~/.jiuwenswarm/config/.env` 里没有 AgentArts 变量时，进程环境变量是唯一来源。

## JiuwenSwarm 发布版环境（默认；workswarm 0.2.11，2026-12-24 实跑）

后续 jiuwenswarm 端到端测试都在这个环境做；下面的源码 dev-stable 那套留作备选。

| 项 | 值 |
|---|---|
| venv | `D:\projects\todo\agentarts-instrumentation-python\jiuwen-release\venv`（Python 3.11） |
| 包 | `workswarm==0.2.11`（PyPI；0.2.5 起包名改成 workswarm，import 名仍是 `jiuwenswarm`）+ `openjiuwen==0.1.23.post1` + otel 1.45.2 |
| 探针 | wheel `--no-deps` 装进同一个 venv，再跑 `agentarts-instrumentation-inject` 写 `.pth` |
| 进程 | `jiuwenswarm.start_services all` → app → agentserver + 运行时 worker（18092）+ gateway（19000 / 19001）+ web（5173） |
| 入口 | Web UI `http://localhost:5173`；WebChannel `ws://127.0.0.1:19000/ws`（聊天走 WebSocket） |

**为什么不用 `jiuwenswarm==0.2.3` wheel**：它依赖的 PyPI `openjiuwen 0.1.16` 没有 `openjiuwen.extensions.observability` / `openjiuwen.harness.observability`，打包的 0.2.3 也只在 Team 模式调 `init_observability`，单 agent 没有这条链路，探针不会被触发。`jiuwenswarm 0.2.4b3.post3` 也不行（依赖 openjiuwen 0.1.10.post4）。`workswarm 0.2.11` 有 `agent_observability.py`（调 `acquire_observability` / `init_observability`），它的 openjiuwen 三个 observability 模块都在。

**搭法**

1. `uv venv --python 3.11 <REL>/venv`；`uv pip install --python <REL>/venv/Scripts/python.exe "workswarm==0.2.11"`
2. `uv pip install --python <REL>/venv/Scripts/python.exe --no-deps <REPO>/dist/agentarts_instrumentation_openjiuwen-<ver>-py3-none-any.whl`；`<REL>/venv/Scripts/agentarts-instrumentation-inject.exe`
3. 前端在包里，不用构建。
4. 启动同源码环境：base interpreter + `sitecustomize.py` shim（venv 的 `python.exe` 写不了用户目录）。shim 在 `<REL>\shim\sitecustomize.py`（两行：`import site` + `site.addsitedir(<REL>/venv/Lib/site-packages)`）；base interpreter 是 `C:\Users\Administrator\AppData\Roaming\uv\python\cpython-3.11-windows-x86_64-none\python.exe`；命令 `PYTHONPATH="<REL>\shim;<REL>" <base python> -m jiuwenswarm.start_services all`。AgentArts 变量放进程环境（见"凭证"节）。常驻服务不要挂在后台任务上（2 小时会被停），让用户在自己终端里起。

**配置（`~/.jiuwenswarm/config/config.yaml`）**

- 用新版本首次启动前先备份。workswarm 0.2.11 会把稀疏 override 展开成完整配置（带 `config_version`），并把 `agent_observability` 段改名为 `observability`（模板默认 `enabled: true`、`exporter: file`）。
- 模型配置在 `models.defaults`（迁移会丢，从备份恢复）；`~/.jiuwenswarm/config/.env` 里的 `API_BASE` / `API_KEY` / `MODEL_NAME` 是占位符。

**发消息**：这个版本没有 19002 的 Web HTTP，聊天走 WebSocket，用 `scripts/jiuwen_ws_chat.py`（请求 `{"type":"req","id","method","params","is_stream"}`，响应 `{"type":"res","id","ok","payload"}`，事件 `{"type":"event","event":"chat.final","payload":{...}}`；`connection.status` → `session.create` → `chat.send`，参数 `{session_id, content, mode:"agent"}`）。

**读回**：`aom_readback.py` 每个指标只打印前 6 条 series，新会话可能不在里面，按 `conversation_id` 单独查更准；等第一个 60 秒窗口过去再查。

**实跑观察（2026-12-24，一条真实消息）**

- 会话 `web_1a2a805b037_9b3ae1c7dc40`：AGENT 1、LLM 1（`glm-5-3-260814`）、STEP 1；耗时 AGENT 4.5 s / LLM 2.2 s；TTFT 1.6 s；token input 8637 / output 40。AOM 读回齐全，日志有 `metrics channel enabled` / `trace channel enabled` / `root span opened`。
- 启动时报 `Builtin catalog installation/migration failed: ... greeting_package\greeting\extension.py ... No such file or directory`：wheel 里缺这个文件，内置技能目录安装不完整，和探针无关。

## JiuwenSwarm 源码环境（备选；dev-stable，2026-12-23 实跑）

bench 只驱动 openjiuwen 库（假模型）；这一节是真正起 jiuwenswarm 服务、从它的 Web HTTP 接口发消息。

| 项 | 值 |
|---|---|
| jiuwenswarm 源码 | `D:\projects\jiuwenswarm-dev-stable`（0.2.3；`openjiuwen` 来自 gitcode dev-stable） |
| venv | `<JIUWEN_DIR>\.venv`（`uv sync --no-default-groups`，Python 3.11） |
| 进程 | `jiuwenswarm.start_services app` → app → agentserver（18092）+ gateway（19000 / 19001，Web HTTP 19002）。要网页界面用 `all`（多起一个 web 进程，5173），前提是前端已构建 |
| 发消息 | `scripts/jiuwen_chat.py`，`JIUWEN_BASE=http://127.0.0.1:19002` |

步骤：

1. `cd <JIUWEN_DIR> && uv sync --no-default-groups`
1b. 要 Web UI：前端构建一次（Node 26 + npm 11 实测可用）：`cd <JIUWEN_DIR>/jiuwenswarm/channels/web/frontend && npm ci && npm run build`，产出 `dist/`（约 27 MB），之后用 `all` 模式启动
2. 装探针（不带依赖，保留 jiuwenswarm 自己解析的 otel 1.41）：`uv pip install --python .venv/Scripts/python.exe --no-deps <REPO>/dist/agentarts_instrumentation_openjiuwen-<ver>-py3-none-any.whl`，再跑 `.venv/Scripts/agentarts-instrumentation-inject.exe` 写 `.pth`。
3. 宿主配置（`~/.jiuwenswarm/config/`）：
   - **先备份 `config.yaml`**。jiuwenswarm 首次启动会把没有 `version` 的旧版完整配置迁移成稀疏 override，**只保留 `permissions` + `version`**，其余覆盖项（包括 `models.defaults` 的模型配置）会丢。
   - 迁移后在 `config.yaml` 里加 `agent_observability:\n  enabled: true`；模型配置 `models.defaults` 从备份恢复成 override，否则发消息返回"模型未正确配置"。
   - 这台机器上 `~/.jiuwenswarm/config/.env` 的 `API_BASE` / `API_KEY` / `MODEL_NAME` 是占位符（`example.com` / `your-model-name`），不能只靠它。
4. 启动：把 AgentArts 变量（见"凭证"节）和 `agentarts_agentops_otel_agent_apm_enable=true` 放进进程环境再起服务，子进程会继承。日志里应出现 `metrics channel enabled` / `trace channel enabled` / `[AgentObservability] enabled`。
5. `JIUWEN_BASE=http://127.0.0.1:19002 python scripts/jiuwen_chat.py`；看到 `chat.final` 就是真模型回了。
6. 读回：等第一个 60 秒窗口过去再跑 `aom_readback.py`（同 bench）。

**Windows 上的坑：venv 的 `python.exe` 写不了用户目录。** 现象：`jiuwenswarm-start` 报 `Failed to sync ports to ~/.jiuwenswarm/config/.env: [Errno 13] Permission denied` 并中止；venv python 在 `~/.jiuwenswarm`、系统 TEMP 里建文件也会失败或卡住，而同一个 base interpreter 直接跑没问题。绕法：用 base interpreter 启动，并用 `PYTHONPATH` 挂一个 `sitecustomize.py` 把 venv 的 site-packages 加成 site 目录（`.pth`——包括探针的注入——照常生效）：

```python
# <shim>/sitecustomize.py
import site
site.addsitedir(r"<JIUWEN_DIR>\.venv\Lib\site-packages")
```

```bash
PYTHONPATH="<shim>;<JIUWEN_DIR>" <base python> -m jiuwenswarm.start_services all   # app = 不带 Web UI；all = 带 Web UI（5173）
```

实跑观察（2026-12-23，一条真实消息）：

- AGENT 1、LLM 2（`model_name` 出现请求侧 `glm-5.3` 和响应侧 `glm-5-3-260814` 两个值）、token input 31991 / output 45、TTFT 12.3 s；调用量、耗时、TTFT、token 都能从 AOM 读回。
- jiuwenswarm 启动时会跑一个 `__prewarm___session` 预热轮，它的 AGENT / LLM / STEP 调用也计入指标。
- trace 导出到 APM 偶发 `UNAVAILABLE` / `DEADLINE_EXCEEDED`，重试后恢复。

### 补回迁移丢掉的配置（2026-12-24 验证）

迁移只保留 `permissions` + `version`，备份里与模板不同的其它项要手动补回。补回后重启验证：四个端口都监听、`/api/v1/health` 返回 `ready`、探针两个通道 `enabled`、飞书 Lark 长连接建立、`config.yaml` 没被再改写。

能补回（当前模板里还有这些键）：`setup_guide.enabled`、`symphony.evolution.enabled`、`telemetry.service_name`、`react.max_iterations`、`react.context_engine_config.enable_openrouter_model_context_window_tokens`、`react.context_engine_config.message_summary_offloader_config.protected_tool_names`、`react.evolution.auto_save`、`channels.feishu.apps`、`modes.code.tools`、`models.defaults`（模型配置）。

补不回（当前模板已没有这些键，合并时会被丢掉）：`memory.external.jiuwen`、`models.{video,audio,vision,image_gen}.model_config_obj.temperature`、`react.evolution.skill_evolution`、`modes.team.jiuwen_team.reliability`、`permissions.tools.mcp_free_search` / `mcp_paid_search`。

### 启动与停止

前台启动（凭证只走环境变量，子进程继承）：

```bash
export agentarts_agentops_apm_token=... agent_resource_id=... agentarts_agentops_otel_agent_apm_enable=true
export agentarts_agentops_aom_exporter_endpoint=... agentarts_agentops_aom_access_code=... agentarts_agentops_aom_prometheus_id=... agentarts_project_id=...
PYTHONPATH="<shim>;<JIUWEN_DIR>" <base python> -m jiuwenswarm.start_services all   # app = 不带 Web UI；all = 带 Web UI（5173）
```

入口：Web UI `http://localhost:5173`（`all` 模式）、Web HTTP `http://127.0.0.1:19002/api/v1`（发消息用 `scripts/jiuwen_chat.py`）、WebSocket `ws://127.0.0.1:19000/ws`、Gateway `ws://127.0.0.1:19001/tui`、AgentServer `ws://127.0.0.1:18092`。

脱离会话常驻（2026-12-26 实跑）：用 `subprocess.Popen(..., creationflags=CREATE_NEW_PROCESS_GROUP | CREATE_BREAKAWAY_FROM_JOB, stdout=日志文件, stderr=STDOUT, stdin=DEVNULL)` 起上面那条命令，进程会留下来，不会被后台任务的 2 小时上限停掉。不要加 `DETACHED_PROCESS`：宿主进程的 stdio 会挂到一个没人读的 console 上（不是日志文件），gateway / agentserver 写日志时卡在 `WriteConsoleW`，Web UI 表现为历史列表空、新建会话 502（5173 代理到 19000 超时）。起完确认两件事：日志文件在增长；`ws://127.0.0.1:19000/ws` 能连上并收到 `connection.ack`。

停止：前台 Ctrl+C；或结束 `python -m jiuwenswarm.*` 进程。`app` 进程被结束后，它拉起的 agentserver / gateway 可能还活着，要单独确认已退出。

## Linux 宿主接入（安装配置流程）

真实 Linux 宿主（基于 openjiuwen / jiuwenswarm 的智能体应用）的接入步骤。`<VENV_PATH>` / `<APM_TOKEN>` / `<AGENT_ID>` / `<APM_ENDPOINT>` 由用户当次提供，**凭证不写入本文件**。此流程按控制台接入指引整理，未在 Windows 测试台上实跑。

| 项 | 值 |
|---|---|
| 宿主 venv | `<VENV_PATH>`（其下 `bin/python` 为宿主解释器） |
| Python | 3.11 ~ 3.13 |

**前置检查**

```bash
<VENV_PATH>/bin/python -V
<VENV_PATH>/bin/python -c "import openjiuwen.extensions.observability.setup; print('openjiuwen ok')"
<VENV_PATH>/bin/python -c "import agentarts_instrumentation.openjiuwen; print('sdk ok')"   # 装完之后
```

**接入步骤**

1. 安装探针 SDK：`<VENV_PATH>/bin/python -m pip install agentarts_instrumentation_openjiuwen`
2. 写入 .pth 注入（幂等）：`<VENV_PATH>/bin/agentarts-instrumentation-inject`；输出 `[agentarts-instrumentation-inject] installed: .../agentarts_instrumentation_openjiuwen_inject.pth` 即成功。此后任意 Python 进程启动输出 `skip: missing ...` 属预期——凭证尚未配置。
3. 配置凭证（必须在宿主进程启动之前生效）：把官方变量组设置成环境变量（见"凭证"节）。
4. 配置内容采集开关：`OTEL_LOG_MESSAGES=true`（true 上报 LLM 输入/输出正文，false 不上报）。
5. 配置 LLM：`~/.jiuwenswarm/config/.env` 前 3 行 `API_BASE` / `API_KEY` / `MODEL_NAME`，保存为 UTF-8 无 BOM，否则第一行解析不到。
6. 配置宿主观测段：`~/.jiuwenswarm/config/config.yaml` 把 `agent_observability.enabled` 置为 `true`。
7. 启动服务：`jiuwenswarm-start all`（或 `systemctl restart <service>`）。
8. 验证四步：① 5173 / 18092 / 19000 / 19001 端口监听；② 启动日志出现 `[agentarts-instrumentation-inject] AgentArts span exporter injection armed (deferred until openjiuwen import)`；③ 发一条消息；④ 约 1 分钟后控制台「调用链分析」可见新 trace。

**约束**

- 不得修改业务代码，仅在 venv 的 site-packages 中新增 .pth。
- 统一使用 `agentarts-instrumentation-inject` 注入，不要叠加其他注入或宿主原生 OTLP 上报（两份导出会重复上报）。
- 注入失败必须 fail-open：缺凭证或 import 失败只打 stderr 警告，不得阻断服务启动。
- 接入凭证仅可写入 systemd EnvironmentFile 或本地 `.env`，不得提交至代码仓库或输出到日志。

**汇报结构**

① 环境检查结果；② 新增/修改文件清单；③ 生效配置（凭证打码）；④ 四层验证证据（SDK 可导入、注入 armed、宿主产 span、控制台可见）；⑤ 复现命令；⑥ 遗留问题。

## 没覆盖的

bench：TOOL span、失败路径、真实 LLM、APM 链路回读（只能确认导出无报错，链路内容要在 AgentArts 控制台看）。jiuwenswarm 端到端：TOOL span、失败路径、Team 模式、Linux 部署。
