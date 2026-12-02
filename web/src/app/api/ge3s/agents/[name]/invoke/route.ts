import { NextResponse } from "next/server";
import { z } from "zod";
import { forwardToBackend } from "@/lib/backend-client";

const InvokeSchema = z.object({
  payload: z.record(z.string(), z.unknown()),
  source_layer: z.string().optional(),
});

export async function POST(
  request: Request,
  context: { params: Promise<{ name: string }> },
) {
  const { name } = await context.params;
  const parsed = InvokeSchema.safeParse(await request.json().catch(() => null));
  if (!parsed.success) {
    return NextResponse.json(
      { error: { code: "invalid_request", message: "Invalid invoke payload." } },
      { status: 400 },
    );
  }
  return forwardToBackend(`/api/v1/agents/${encodeURIComponent(name)}/invoke`, {
    method: "POST",
    body: {
      payload: parsed.data.payload,
      source_layer: parsed.data.source_layer ?? "ge3s_web_workbench",
    },
  });
}
