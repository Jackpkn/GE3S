import { forwardToBackend } from "@/lib/backend-client";

export async function DELETE(
  _request: Request,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params;
  return forwardToBackend(`/api/v1/memory/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
}
