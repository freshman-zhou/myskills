# Read a bench run's metrics back from AOM.
# Env: AOM_PROM_BASE (https://aom.<region>.myhuaweicloud.com/v1/<project_id>/<prom_id>),
#      AOM_TOKEN (aom_access_code), AOM_RESOURCE_ID (the agent_resource_id used in the run).
import os
import time

import requests

BASE = os.environ["AOM_PROM_BASE"].rstrip("/")
TOKEN = os.environ["AOM_TOKEN"]
RESOURCE = os.environ["AOM_RESOURCE_ID"]
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
METRICS = (
    "genai_call_count",
    "genai_call_errors_count",
    "genai_call_duration_seconds_sum",
    "genai_call_duration_seconds_bucket",
    "genai_time_to_first_token_seconds_sum",
    "genai_time_to_first_token_seconds_bucket",
    "genai_token_usage_count",
)
HIDDEN = {
    "__name__",
    "instance",
    "job",
    "resource_id",
    "resource_type",
    "agentarts_project_id",
    "probe_version",
}


def query(path: str, **params) -> list:
    resp = requests.get(BASE + path, headers=HEADERS, params=params, timeout=20)
    resp.raise_for_status()
    return resp.json().get("data", {}).get("result", [])


def changes(values) -> list:
    """Consecutive distinct values with their first timestamps."""
    out = []
    for ts, value in values:
        if not out or out[-1][1] != value:
            out.append((time.strftime("%H:%M:%S", time.localtime(ts)), value))
    return out


now = int(time.time())
for name in METRICS:
    series = query(
        "/api/v1/query_range",
        query=f'{name}{{resource_id="{RESOURCE}"}}',
        start=now - 1800,
        end=now,
        step=60,
    )
    print(f"{name}: {len(series)} series")
    for item in series[:6]:
        labels = {key: value for key, value in item["metric"].items() if key not in HIDDEN}
        print("   ", labels, changes(item["values"]))

window_calls = (
    "sum by(resource_id, resource_type, agentarts_project_id, span_kind)("
    f'sum_over_time(genai_call_count{{resource_id="{RESOURCE}", '
    'span_kind=~"AGENT|LLM|TOOL|STEP|MEMORY"}[10m]))'
)
print("PromQL rows (window call volume):")
for item in query("/api/v1/query", query=window_calls):
    print("   ", item["metric"], item["value"][1])
