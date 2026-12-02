import { NextResponse } from "next/server";
import { z } from "zod";
import { forwardToBackend } from "@/lib/backend-client";

const ChatSchema = z.object({
  message: z.string().min(1).max(6000),
  history: z
    .array(
      z.object({
        role: z.enum(["user", "assistant"]),
        content: z.string().min(1),
      }),
    )
    .optional(),
  preferred_agent: z.string().nullable().optional(),
});

export async function POST(request: Request) {
  const parsed = ChatSchema.safeParse(await request.json().catch(() => null));
  if (!parsed.success) {
    return NextResponse.json(
      { error: { code: "invalid_request", message: "Message must be non-empty." } },
      { status: 400 },
    );
  }
  return forwardToBackend("/api/v1/chat", {
    method: "POST",
    body: parsed.data,
  });
}
