import { NextResponse } from "next/server";
import { z } from "zod";
import { forwardToBackend } from "@/lib/backend-client";

const RenameThreadSchema = z.object({
  title: z.string().min(1).max(120),
});

export async function GET(
  _request: Request,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params;
  return forwardToBackend(`/api/v1/threads/${encodeURIComponent(id)}`);
}

export async function PATCH(
  request: Request,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params;
  const parsed = RenameThreadSchema.safeParse(await request.json().catch(() => null));
  if (!parsed.success) {
    return NextResponse.json(
      { error: { code: "invalid_request", message: "Title must be non-empty." } },
      { status: 400 },
    );
  }
  return forwardToBackend(`/api/v1/threads/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: parsed.data,
  });
}

export async function DELETE(
  _request: Request,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params;
  return forwardToBackend(`/api/v1/threads/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
}
