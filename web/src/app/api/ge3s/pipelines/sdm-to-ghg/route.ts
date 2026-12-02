import { NextResponse } from "next/server";
import { z } from "zod";
import { forwardToBackend } from "@/lib/backend-client";

const PipelineSchema = z.object({
  organization_label: z.string().optional(),
  reporting_year: z.number().int().optional(),
  records: z.array(z.record(z.string(), z.unknown())).min(1),
  audience: z.enum(["executive", "regulatory", "technical"]).optional(),
  sections: z.array(z.string()).optional(),
});

export async function POST(request: Request) {
  const parsed = PipelineSchema.safeParse(await request.json().catch(() => null));
  if (!parsed.success) {
    return NextResponse.json(
      { error: { code: "invalid_request", message: "Provide at least one record." } },
      { status: 400 },
    );
  }
  return forwardToBackend("/api/v1/pipelines/sdm-to-ghg", {
    method: "POST",
    body: { ...parsed.data, source_layer: "ge3s_web_pipeline" },
  });
}
