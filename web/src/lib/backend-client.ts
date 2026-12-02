import { NextResponse } from "next/server";

const BASE_URL = (process.env.GE3S_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const API_KEY = process.env.GE3S_API_KEY || "dev-ge3s-local-key";

interface ForwardOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  authenticated?: boolean;
}

function backendUnreachableResponse(err: unknown): NextResponse {
  const detail = err instanceof Error ? err.message : "Failed to reach GE3S API backend.";
  return NextResponse.json(
    {
      error: {
        code: "backend_unreachable",
        message: `Could not connect to FastAPI service at ${BASE_URL}. Start it with 'uv run ge3s-agents'.`,
        details: { cause: detail },
      },
    },
    { status: 502 },
  );
}

export async function forwardToBackend(
  path: string,
  options: ForwardOptions = {},
): Promise<NextResponse> {
  const { method = "GET", body, authenticated = true } = options;
  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (authenticated) {
    headers["X-API-Key"] = API_KEY;
  }
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  try {
    const upstream = await fetch(`${BASE_URL}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      cache: "no-store",
    });

    const text = await upstream.text();
    let parsed: unknown;
    try {
      parsed = text ? JSON.parse(text) : {};
    } catch {
      parsed = { error: { code: "invalid_upstream_json", message: text } };
    }

    return NextResponse.json(parsed, { status: upstream.status });
  } catch (err) {
    return backendUnreachableResponse(err);
  }
}

export async function streamFromBackend(
  path: string,
  body: unknown,
  signal?: AbortSignal,
): Promise<Response> {
  try {
    const upstream = await fetch(`${BASE_URL}${path}`, {
      method: "POST",
      headers: {
        Accept: "text/event-stream",
        "Content-Type": "application/json",
        "X-API-Key": API_KEY,
      },
      body: JSON.stringify(body),
      cache: "no-store",
      signal,
    });

    if (!upstream.ok || !upstream.body) {
      const text = await upstream.text().catch(() => "");
      let parsed: unknown;
      try {
        parsed = text ? JSON.parse(text) : { error: { message: `Upstream error (${upstream.status})` } };
      } catch {
        parsed = { error: { code: "upstream_stream_error", message: text || `Upstream error (${upstream.status})` } };
      }
      return NextResponse.json(parsed, { status: upstream.status || 502 });
    }

    return new Response(upstream.body, {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache, no-transform",
        Connection: "keep-alive",
        "X-Accel-Buffering": "no",
      },
    });
  } catch (err) {
    return backendUnreachableResponse(err);
  }
}
