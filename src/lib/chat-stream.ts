import { z } from "zod";
import {
  ApiError,
  UNAUTHORIZED_EVENT,
  buildUrl,
  chatMetaSchema,
  getToken,
  toolCallSchema,
} from "./api";

const doneSchema = chatMetaSchema.extend({ message: z.string() });
export type ChatDone = z.infer<typeof doneSchema>;
export type ToolResult = z.infer<typeof toolCallSchema>;

export interface ChatHandlers {
  onStatus?: (mode: string, model: string | null, note: string | null) => void;
  onToolCall?: (call: { id: number; name: string; arguments: Record<string, unknown> }) => void;
  onToolResult?: (result: ToolResult) => void;
  onToken?: (text: string) => void;
  onTokenReset?: () => void;
  onCartChanged?: () => void;
  onDone?: (done: ChatDone) => void;
}

/** One Genie turn over Server-Sent Events (POST, so the bearer token stays in a header). */
export async function streamChat(
  message: string,
  handlers: ChatHandlers,
  signal: AbortSignal,
): Promise<void> {
  const token = getToken();
  if (!token) throw new ApiError("Please sign in to talk to Genie.", "http", 401);
  let response: Response;
  try {
    response = await fetch(buildUrl("/api/chat/stream"), {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ message }),
      signal,
    });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError(
      "Can't reach Genie right now. Check your connection and try again.",
      "network",
    );
  }
  if (response.status === 401) {
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    throw new ApiError("Please sign in again.", "http", 401);
  }
  if (!response.ok || !response.body) {
    throw new ApiError(
      "Genie couldn't take that message. Please try again.",
      "http",
      response.status,
    );
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finished = false;

  const dispatch = (raw: string) => {
    const dataLine = raw.split("\n").find((line) => line.startsWith("data:"));
    if (!dataLine) return;
    let event: unknown;
    try {
      event = JSON.parse(dataLine.slice(5));
    } catch {
      return;
    }
    const record = event as Record<string, unknown>;
    switch (record["type"]) {
      case "status":
        handlers.onStatus?.(
          String(record["mode"] ?? ""),
          typeof record["model"] === "string" ? record["model"] : null,
          typeof record["note"] === "string" ? record["note"] : null,
        );
        break;
      case "tool_call":
        handlers.onToolCall?.({
          id: Number(record["id"]),
          name: String(record["name"]),
          arguments: (record["arguments"] as Record<string, unknown>) ?? {},
        });
        break;
      case "tool_result": {
        const parsed = toolCallSchema.safeParse(record);
        if (parsed.success) handlers.onToolResult?.(parsed.data);
        break;
      }
      case "token":
        handlers.onToken?.(String(record["text"] ?? ""));
        break;
      case "token_reset":
        handlers.onTokenReset?.();
        break;
      case "cart_changed":
        handlers.onCartChanged?.();
        break;
      case "done": {
        const parsed = doneSchema.safeParse(record);
        if (!parsed.success)
          throw new ApiError("Genie sent a reply this app doesn't understand.", "invalid");
        finished = true;
        handlers.onDone?.(parsed.data);
        break;
      }
      case "error":
        throw new ApiError(
          String(
            record["message"] ?? "Genie hit a problem. Check your cart and orders before retrying.",
          ),
          "http",
          500,
        );
      default:
        break;
    }
  };

  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let index = buffer.indexOf("\n\n");
    while (index !== -1) {
      dispatch(buffer.slice(0, index));
      buffer = buffer.slice(index + 2);
      index = buffer.indexOf("\n\n");
    }
  }
  if (!finished)
    throw new ApiError(
      "The connection to Genie dropped. Check your cart and orders before retrying.",
      "network",
    );
}
