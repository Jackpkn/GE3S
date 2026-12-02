export interface SSEMessage {
  event: string;
  data: unknown;
}

function parseFrame(frame: string): SSEMessage | null {
  let eventName = "message";
  const dataLines: string[] = [];

  for (const rawLine of frame.split("\n")) {
    const line = rawLine.trimEnd();
    if (!line || line.startsWith(":")) continue;
    if (line.startsWith("event:")) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trimStart());
    }
  }

  if (dataLines.length === 0) return null;
  const joined = dataLines.join("\n");
  try {
    return { event: eventName, data: JSON.parse(joined) };
  } catch {
    return { event: eventName, data: joined };
  }
}

export async function consumeSSE(
  response: Response,
  onMessage: (message: SSEMessage) => void,
): Promise<void> {
  if (!response.body) {
    throw new Error("Streaming response had no readable body.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true }).replaceAll("\r\n", "\n");
      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        const rawFrame = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const parsed = parseFrame(rawFrame);
        if (parsed) onMessage(parsed);
        boundary = buffer.indexOf("\n\n");
      }
    }

    buffer += decoder.decode().replaceAll("\r\n", "\n");
    if (buffer.trim()) {
      const parsed = parseFrame(buffer);
      if (parsed) onMessage(parsed);
    }
  } finally {
    reader.releaseLock();
  }
}
