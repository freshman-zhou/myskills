# Bench host: a real openjiuwen runtime with the probe injected via .pth.
# Drives turns in the production order (Runner.start -> acquire_observability ->
# init_observability -> run-span root -> Model.invoke against a fake client, no
# network), then shuts down so the probe flushes the last metric window.
# Credentials come from the process environment (set by the launcher).
import asyncio
import os
import time


def fake_response(content: str, input_tokens: int, output_tokens: int):
    from openjiuwen.core.foundation.llm.schema.message import AssistantMessage, UsageMetadata

    usage = UsageMetadata(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=input_tokens + output_tokens,
        model_name="bench-model",  # what a real client reports; 0.1.16 reads it into gen_ai.response.model
    )
    return AssistantMessage(content=content, usage_metadata=usage)


class FakeModelClient:
    def __init__(self, response) -> None:
        self._response = response

    async def invoke(self, *args, **kwargs):
        return self._response

    async def stream(self, *args, **kwargs):
        from openjiuwen.core.foundation.llm.schema.message_chunk import AssistantMessageChunk

        usage = self._response.usage_metadata
        yield AssistantMessageChunk(content="bench ", usage_metadata=usage)
        yield AssistantMessageChunk(content="answer", usage_metadata=usage)


async def main() -> None:
    import openjiuwen.core.foundation.llm.model as model_module

    model_module.create_model_client = lambda client_config, model_config=None: FakeModelClient(
        fake_response("bench answer", 18, 64)
    )

    from openjiuwen.core.foundation.llm.model import Model
    from openjiuwen.core.foundation.llm.schema.config import ModelClientConfig, ModelRequestConfig
    from openjiuwen.core.runner.runner import Runner
    from openjiuwen.extensions.observability import setup as oj_setup
    from openjiuwen.extensions.observability.config import ObservabilityConfig
    from openjiuwen.harness.observability import acquire_observability
    from openjiuwen.harness.observability.run_span import (
        close_agent_run_span,
        open_agent_run_span,
        stamp_run_output,
    )

    await Runner.start()
    cfg = ObservabilityConfig(enabled=True, service_name="bench-host", exporter="console")
    acquire_observability(cfg)
    oj_setup.init_observability(cfg)  # no override: the probe injects via the patched init

    model = Model(
        ModelClientConfig(client_provider="DeepSeek", api_key="fake-key", api_base="http://fake"),
        # 0.1.16 declares the field with alias "model"; model_name= would be ignored.
        ModelRequestConfig(model="bench-model"),
    )

    turns = int(os.environ.get("BENCH_TURNS", "8"))
    gap = float(os.environ.get("BENCH_GAP_S", "10"))
    for index in range(turns):
        tag = f"bench-turn-{index}"
        streaming = index == turns - 1  # the last turn streams, to exercise TTFT
        handle = open_agent_run_span(session_id=tag, mode="code")
        try:
            question = f"bench question {index}"
            if streaming:
                async for _ in model.stream(question):
                    pass
                response = None
            else:
                response = await model.invoke(question)
        except Exception as exc:  # noqa: BLE001 - report and keep the run going
            print(f"turn {index} FAILED: {type(exc).__name__}: {exc}", flush=True)
            close_agent_run_span(handle, session_id=tag, exception=exc, error_type=type(exc).__name__)
            continue
        answer = "bench answer"
        usage = getattr(response, "usage_metadata", None)
        if usage is not None:
            handle.set_attribute("gen_ai.usage.input_tokens", int(usage.input_tokens))
            handle.set_attribute("gen_ai.usage.output_tokens", int(usage.output_tokens))
        stamp_run_output(handle, answer)
        close_agent_run_span(handle, session_id=tag, output=answer)
        print(f"turn {index}{' (stream)' if streaming else ''} done at {time.strftime('%H:%M:%S')}", flush=True)
        if index < turns - 1:
            await asyncio.sleep(gap)

    oj_setup.shutdown_observability()
    await Runner.stop()


print(f"BENCH START {time.strftime('%H:%M:%S')}", flush=True)
asyncio.run(main())
print(f"BENCH DONE {time.strftime('%H:%M:%S')}", flush=True)
