import { NextResponse } from "next/server";
import { forwardToBackend } from "@/lib/backend-client";
import { ChatRequestSchema } from "@/lib/chat-schema";

export async function POST(request: Request) {
  const parsed = ChatRequestSchema.safeParse(await request.json().catch(() => null));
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
