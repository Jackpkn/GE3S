import { NextResponse } from "next/server";
import { z } from "zod";
import { forwardToBackend } from "@/lib/backend-client";

const UpsertMemorySchema = z.object({
  memory_key: z.string().min(2).max(120),
  category: z.enum(["semantic", "preference", "episodic"]).default("semantic"),
  content: z.string().min(3).max(800),
  confidence: z.number().min(0).max(1).optional(),
});

export async function GET(request: Request) {
  const { searchParams } = new URL(request.url);
  const query = new URLSearchParams();
  const category = searchParams.get("category");
  const q = searchParams.get("query");
  const limit = searchParams.get("limit") || "50";
  if (category) query.set("category", category);
  if (q) query.set("query", q);
  query.set("limit", limit);
  return forwardToBackend(`/api/v1/memory?${query.toString()}`);
}

export async function POST(request: Request) {
  const parsed = UpsertMemorySchema.safeParse(await request.json().catch(() => null));
  if (!parsed.success) {
    return NextResponse.json(
      { error: { code: "invalid_request", message: "Memory key and content are required." } },
      { status: 400 },
    );
  }
  return forwardToBackend("/api/v1/memory", {
    method: "POST",
    body: parsed.data,
  });
}
