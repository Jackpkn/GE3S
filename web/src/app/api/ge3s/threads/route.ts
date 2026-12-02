import { NextResponse } from "next/server";
import { z } from "zod";
import { forwardToBackend } from "@/lib/backend-client";

const CreateThreadSchema = z.object({
  title: z.string().max(120).nullable().optional(),
});

export async function GET(request: Request) {
  const { searchParams } = new URL(request.url);
  const query = new URLSearchParams();
  const search = searchParams.get("search");
  const limit = searchParams.get("limit") || "50";
  if (search) query.set("search", search);
  query.set("limit", limit);
  return forwardToBackend(`/api/v1/threads?${query.toString()}`);
}

export async function POST(request: Request) {
  const raw = await request.json().catch(() => ({}));
  const parsed = CreateThreadSchema.safeParse(raw);
  if (!parsed.success) {
    return NextResponse.json(
      { error: { code: "invalid_request", message: "Invalid thread payload." } },
      { status: 400 },
    );
  }
  return forwardToBackend("/api/v1/threads", {
    method: "POST",
    body: parsed.data,
  });
}
