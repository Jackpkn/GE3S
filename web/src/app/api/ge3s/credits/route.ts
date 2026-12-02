import { forwardToBackend } from "@/lib/backend-client";

export async function GET() {
  return forwardToBackend("/api/v1/credits/estimates");
}
