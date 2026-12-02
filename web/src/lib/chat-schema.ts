import { z } from "zod";

export const ChatRequestSchema = z.object({
  message: z.string().min(1).max(6000),
  thread_id: z.string().nullable().optional(),
  history: z
    .array(
      z.object({
        role: z.enum(["user", "assistant"]),
        content: z.string().min(1),
      }),
    )
    .optional(),
  preferred_agent: z.string().nullable().optional(),
  use_memory: z.boolean().optional(),
});
