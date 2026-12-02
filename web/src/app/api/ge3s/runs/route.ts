import { forwardToBackend } from "@/lib/backend-client";

export async function GET(request: Request) {
  const { searchParams } = new URL(request.url);
  const limit = Number(searchParams.get("limit") || "25");
  const safeLimit = Number.isFinite(limit) ? Math.min(200, Math.max(1, limit)) : 25;
  return forwardToBackend(`/api/v1/agents/runs?limit=${safeLimit}`);
}
