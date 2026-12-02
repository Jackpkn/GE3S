"""Amazon Bedrock Converse API provider adapter."""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from collections.abc import AsyncIterator
from typing import Any

import boto3
import botocore.session
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import BaseModel, ValidationError

from ge3s_agents.core.config import Settings
from ge3s_agents.core.exceptions import ProviderConfigError, ProviderTransientError
from ge3s_agents.llm.base import LLMResult, ModelTier, StreamChunk, TokenUsage
from ge3s_agents.llm.schema_utils import build_inlined_schema, extract_json_object

_TRANSIENT_CODES = frozenset(
    {
        "ThrottlingException",
        "TooManyRequestsException",
        "ServiceUnavailableException",
        "InternalServerException",
        "ModelTimeoutException",
        "RequestTimeout",
    }
)

_CACHE_POINT_MODEL_MARKERS = ("anthropic.claude", "amazon.nova")


def supports_explicit_cache_point(model_id: str) -> bool:
    """Return True when the Bedrock model family supports Converse cachePoint blocks."""
    lowered = model_id.lower()
    return any(marker in lowered for marker in _CACHE_POINT_MODEL_MARKERS)


def build_bedrock_system_blocks(
    model_id: str,
    system_prompt: str,
    cacheable_context: str | None = None,
    *,
    enable_cache: bool = True,
) -> list[dict[str, Any]]:
    """Build Converse API system blocks with optional Bedrock prompt cachePoint."""
    blocks: list[dict[str, Any]] = [{"text": system_prompt}]
    if cacheable_context:
        blocks.append({"text": cacheable_context})
    if enable_cache and supports_explicit_cache_point(model_id):
        blocks.append({"cachePoint": {"type": "default"}})
    return blocks


class BedrockLLMProvider:
    """Async wrapper over Amazon Bedrock Runtime Converse API."""

    provider_name = "bedrock"

    def __init__(self, settings: Settings) -> None:
        self._region = settings.aws_region
        self._standard_model = settings.ge3s_bedrock_model_id
        self._fast_model = settings.ge3s_bedrock_fast_model_id
        self._timeout = settings.ge3s_request_timeout_seconds
        self._token = (
            settings.aws_bearer_token_bedrock.get_secret_value()
            if settings.aws_bearer_token_bedrock
            else os.getenv("AWS_BEARER_TOKEN_BEDROCK")
        )
        self._client = self._build_client()

    def _build_client(self) -> Any:
        boto_cfg = Config(read_timeout=int(self._timeout), retries={"max_attempts": 1})
        if self._token:
            os.environ["AWS_BEARER_TOKEN_BEDROCK"] = self._token
            bc_session = botocore.session.Session()
            bc_session.set_config_variable("config_file", os.devnull)
            bc_session.set_config_variable("credentials_file", os.devnull)
            session = boto3.Session(botocore_session=bc_session)
            return session.client("bedrock-runtime", region_name=self._region, config=boto_cfg)
        return boto3.client("bedrock-runtime", region_name=self._region, config=boto_cfg)

    def resolve_model(self, tier: ModelTier = "standard") -> str:
        return self._fast_model if tier == "fast" else self._standard_model

    async def generate_structured[T: BaseModel](
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        tier: ModelTier = "standard",
        max_tokens: int = 2048,
        temperature: float = 0.0,
        cacheable_context: str | None = None,
        enable_cache: bool = True,
    ) -> LLMResult[T]:
        model_id = self.resolve_model(tier)
        tool_name = f"emit_{response_model.__name__.lower()}"
        tool_config = {
            "tools": [
                {
                    "toolSpec": {
                        "name": tool_name,
                        "description": f"Emit structured output for {response_model.__name__}.",
                        "inputSchema": {"json": build_inlined_schema(response_model)},
                    }
                }
            ]
        }
        full_system = f"{system_prompt}\nReturn your final response via the `{tool_name}` tool."
        system_blocks = build_bedrock_system_blocks(
            model_id,
            full_system,
            cacheable_context,
            enable_cache=enable_cache,
        )

        start = time.perf_counter()
        response = await asyncio.to_thread(
            self._invoke_converse,
            model_id=model_id,
            system_blocks=system_blocks,
            user_prompt=user_prompt,
            tool_config=tool_config,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        latency_ms = round((time.perf_counter() - start) * 1000, 2)

        payload = self._extract_payload(response, response_model)
        raw_usage = response.get("usage", {})
        usage = TokenUsage(
            input_tokens=int(raw_usage.get("inputTokens", 0)),
            output_tokens=int(raw_usage.get("outputTokens", 0)),
            cache_read_tokens=int(raw_usage.get("cacheReadInputTokens", 0)),
            cache_write_tokens=int(raw_usage.get("cacheWriteInputTokens", 0)),
        )
        return LLMResult(
            parsed=payload,
            usage=usage,
            model_id=model_id,
            provider=self.provider_name,
            latency_ms=latency_ms,
        )

    def _invoke_converse(
        self,
        *,
        model_id: str,
        system_blocks: list[dict[str, Any]],
        user_prompt: str,
        tool_config: dict[str, Any],
        max_tokens: int,
        temperature: float,
    ) -> dict[str, Any]:
        try:
            return self._client.converse(
                modelId=model_id,
                system=system_blocks,
                messages=[{"role": "user", "content": [{"text": user_prompt}]}],
                toolConfig=tool_config,
                inferenceConfig={"maxTokens": max_tokens, "temperature": temperature},
            )
        except ClientError as exc:
            err = exc.response.get("Error", {})
            code = str(err.get("Code", "Unknown"))
            message = str(err.get("Message", str(exc)))
            if code in _TRANSIENT_CODES:
                msg = f"Bedrock transient error ({code}): {message}"
                raise ProviderTransientError(msg) from exc
            raise ProviderConfigError(f"Bedrock error ({code}): {message}") from exc
        except BotoCoreError as exc:
            raise ProviderTransientError(f"Bedrock transport error: {exc}") from exc

    @staticmethod
    def _extract_payload[T: BaseModel](response: dict[str, Any], response_model: type[T]) -> T:
        blocks = response.get("output", {}).get("message", {}).get("content", [])
        for block in blocks:
            if "toolUse" in block:
                try:
                    return response_model.model_validate(block["toolUse"].get("input", {}))
                except ValidationError as exc:
                    raise ProviderTransientError(
                        f"Bedrock tool output failed schema validation: {exc}"
                    ) from exc

        text_parts = [b["text"] for b in blocks if "text" in b]
        if text_parts:
            try:
                parsed = extract_json_object("\n".join(text_parts))
                return response_model.model_validate(parsed)
            except (json.JSONDecodeError, ValidationError) as exc:
                raise ProviderTransientError(
                    f"Bedrock text fallback failed schema validation: {exc}"
                ) from exc

        raise ProviderTransientError("Bedrock returned no structured payload.")

    async def stream_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        tier: ModelTier = "fast",
        max_tokens: int = 1536,
        temperature: float = 0.0,
        cacheable_context: str | None = None,
        enable_cache: bool = True,
    ) -> AsyncIterator[StreamChunk]:
        """Stream live text chunks from Bedrock Runtime converse_stream."""
        model_id = self.resolve_model(tier)
        system_blocks = build_bedrock_system_blocks(
            model_id,
            system_prompt,
            cacheable_context,
            enable_cache=enable_cache,
        )
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[StreamChunk | Exception | None] = asyncio.Queue()
        stop_event = threading.Event()

        def _enqueue(item: StreamChunk | Exception | None) -> None:
            if not loop.is_closed():
                loop.call_soon_threadsafe(queue.put_nowait, item)

        def _worker() -> None:
            usage = TokenUsage()
            stream = None
            try:
                resp = self._client.converse_stream(
                    modelId=model_id,
                    system=system_blocks,
                    messages=[{"role": "user", "content": [{"text": user_prompt}]}],
                    inferenceConfig={"maxTokens": max_tokens, "temperature": temperature},
                )
                stream = resp.get("stream")
                for event in stream or []:
                    if stop_event.is_set():
                        return
                    delta_text = (
                        event.get("contentBlockDelta", {}).get("delta", {}).get("text")
                    )
                    if delta_text:
                        _enqueue(StreamChunk(delta=delta_text, model_id=model_id))
                    raw_usage = event.get("metadata", {}).get("usage")
                    if raw_usage:
                        usage = TokenUsage(
                            input_tokens=int(raw_usage.get("inputTokens", 0)),
                            output_tokens=int(raw_usage.get("outputTokens", 0)),
                            cache_read_tokens=int(raw_usage.get("cacheReadInputTokens", 0)),
                            cache_write_tokens=int(raw_usage.get("cacheWriteInputTokens", 0)),
                        )
                if not stop_event.is_set():
                    _enqueue(StreamChunk(done=True, usage=usage, model_id=model_id))
            except ClientError as exc:
                err = exc.response.get("Error", {})
                code = str(err.get("Code", "Unknown"))
                msg = str(err.get("Message", str(exc)))
                mapped: Exception = (
                    ProviderTransientError(f"Bedrock stream transient error ({code}): {msg}")
                    if code in _TRANSIENT_CODES
                    else ProviderConfigError(f"Bedrock stream error ({code}): {msg}")
                )
                _enqueue(mapped)
            except BotoCoreError as exc:
                _enqueue(ProviderTransientError(f"Bedrock stream transport error: {exc}"))
            finally:
                if stream is not None and hasattr(stream, "close"):
                    stream.close()
                _enqueue(None)

        threading.Thread(target=_worker, daemon=True).start()

        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                if isinstance(item, Exception):
                    raise item
                yield item
        finally:
            stop_event.set()
