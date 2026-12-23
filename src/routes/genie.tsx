import { useQueryClient } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowUp, Clock, RotateCcw, ShoppingBag, Sparkles, Square } from "lucide-react";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import { toast } from "sonner";
import { z } from "zod";
import { AddControl } from "@/components/food/dish-card";
import { DietMark, SpiceMeter } from "@/components/food/marks";
import { CartPanel } from "@/components/genie/cart-panel";
import { RichText } from "@/components/genie/rich-text";
import { ToolTrace, type LiveTool } from "@/components/genie/tool-trace";
import { ErrorState, SignInPrompt } from "@/components/site/states";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { errorMessage, type ChatFlags, type Suggestion } from "@/lib/api";
import { streamChat } from "@/lib/chat-stream";
import { rupees } from "@/lib/format";
import { dishImage } from "@/lib/images";
import { useCart, useChatHistory, useClearChat } from "@/lib/queries";
import { useSession } from "@/lib/session";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/genie")({
  validateSearch: z.object({ ask: z.string().optional() }),
  head: () => ({
    meta: [
      { title: "Ask Genie — Twiggy Genie" },
      {
        name: "description",
        content:
          "Tell Genie what you want to eat. It searches real menus, fills your cart and orders only when you confirm.",
      },
      { property: "og:title", content: "Ask Genie — Twiggy Genie" },
      {
        property: "og:description",
        content:
          "A food assistant that searches real menus, fills your cart and orders only when you confirm.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: GeniePage,
});

interface Message {
  key: string;
  role: "user" | "assistant";
  content: string;
  tools: LiveTool[];
  suggestions: Suggestion[];
  flags: ChatFlags;
  streaming: boolean;
  failed?: boolean;
}

const STARTERS = [
  "Find vegetarian food near me",
  "Show spicy dishes below ₹300",
  "Recommend something without peanuts",
  "Find something suitable for dinner",
  "Show my cart",
  "Track my order",
];

function GeniePage() {
  const { ask } = Route.useSearch();
  const navigate = Route.useNavigate();
  const { ready, isAuthenticated, token, profile } = useSession();
  const history = useChatHistory();
  const clearChat = useClearChat();
  const cart = useCart();
  const queryClient = useQueryClient();
  const [messages, setMessages] = useState<Message[]>([]);
  const [seeded, setSeeded] = useState(false);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [mode, setMode] = useState<{
    mode: string;
    model: string | null;
    note?: string | null;
  } | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);
  const askedRef = useRef(false);

  // Seed the thread from the server-side conversation memory.
  useEffect(() => {
    if (!history.data || seeded) return;
    setMessages(
      history.data.messages.map((m) => ({
        key: `h-${m.id}`,
        role: m.role === "user" ? "user" : "assistant",
        content: m.content,
        tools: (m.meta.tool_calls ?? []).map((t) => ({
          id: t.id,
          name: t.name,
          arguments: t.arguments,
          result: t,
        })),
        suggestions: m.meta.suggestions ?? [],
        flags: m.meta.flags ?? {},
        streaming: false,
      })),
    );
    setMode({ mode: history.data.mode, model: history.data.model });
    setSeeded(true);
  }, [history.data, seeded]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [messages]);

  useEffect(() => () => abortRef.current?.abort(), []);

  const patchLast = useCallback((patch: (message: Message) => Message) => {
    setMessages((prev) => {
      const last = prev[prev.length - 1];
      if (!last || last.role !== "assistant") return prev;
      return [...prev.slice(0, -1), patch(last)];
    });
  }, []);

  const send = useCallback(
    async (raw: string) => {
      const text = raw.trim();
      if (!text || busy) return;
      setInput("");
      setBusy(true);
      const stamp = Date.now();
      setMessages((prev) => [
        ...prev,
        {
          key: `u-${stamp}`,
          role: "user",
          content: text,
          tools: [],
          suggestions: [],
          flags: {},
          streaming: false,
        },
        {
          key: `a-${stamp}`,
          role: "assistant",
          content: "",
          tools: [],
          suggestions: [],
          flags: {},
          streaming: true,
        },
      ]);
      const controller = new AbortController();
      abortRef.current = controller;
      try {
        await streamChat(
          text,
          {
            onStatus: (nextMode, model, note) =>
              setMode((prev) => ({ mode: nextMode, model: model ?? prev?.model ?? null, note })),
            onToolCall: (call) => patchLast((m) => ({ ...m, tools: [...m.tools, call] })),
            onToolResult: (result) =>
              patchLast((m) => ({
                ...m,
                tools: m.tools.map((t) => (t.id === result.id ? { ...t, result } : t)),
              })),
            onToken: (chunk) => patchLast((m) => ({ ...m, content: m.content + chunk })),
            onTokenReset: () => patchLast((m) => ({ ...m, content: "" })),
            onCartChanged: () => {
              void queryClient.invalidateQueries({ queryKey: ["cart", token] });
              void queryClient.invalidateQueries({ queryKey: ["orders", token] });
            },
            onDone: (done) =>
              patchLast((m) => ({
                ...m,
                content: done.message,
                suggestions: done.suggestions ?? [],
                flags: done.flags ?? {},
                streaming: false,
              })),
          },
          controller.signal,
        );
      } catch (error) {
        const aborted = error instanceof DOMException && error.name === "AbortError";
        patchLast((m) => ({
          ...m,
          streaming: false,
          failed: !aborted,
          content: aborted
            ? m.content || "Stopped."
            : errorMessage(
                error,
                "Genie couldn't finish that. Nothing was ordered. Please try again.",
              ),
        }));
      } finally {
        setBusy(false);
        abortRef.current = null;
        void queryClient.invalidateQueries({ queryKey: ["cart", token] });
        void queryClient.invalidateQueries({ queryKey: ["profile", token] });
      }
    },
    [busy, patchLast, queryClient, token],
  );

  // A question carried over from the home page is sent once the thread is ready.
  useEffect(() => {
    if (!ask || !seeded || askedRef.current) return;
    askedRef.current = true;
    void navigate({ to: ".", search: {}, replace: true });
    void send(ask);
  }, [ask, seeded, send, navigate]);

  if (!ready)
    return (
      <div className="container-page py-16">
        <div className="h-96 animate-pulse rounded-lg bg-muted" />
      </div>
    );
  if (!isAuthenticated) {
    return (
      <SignInPrompt
        title="Sign in to talk to Genie"
        redirect={ask ? `/genie?ask=${encodeURIComponent(ask)}` : "/genie"}
      >
        Genie orders on your behalf, so it needs to know your diet, allergies, budget and delivery
        city. Sign in and it will pick up right where you left off.
      </SignInPrompt>
    );
  }
  if (history.isError)
    return <ErrorState error={history.error} onRetry={() => void history.refetch()} />;

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    void send(input);
  };
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void send(input);
    }
  };
  const reset = () => {
    abortRef.current?.abort();
    clearChat.mutate(undefined, {
      onSuccess: () => {
        setMessages([]);
        toast.success("Started a new conversation");
      },
      onError: (error) => toast.error(errorMessage(error)),
    });
  };

  const cartCount = cart.data?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0;
  const lastIndex = messages.length - 1;

  return (
    <div className="container-page py-5 md:py-7">
      <div className="grid h-[calc(100dvh-7.5rem)] min-h-[32rem] overflow-hidden rounded-lg border border-border bg-card shadow-card lg:grid-cols-[1fr_20rem]">
        <section className="flex min-h-0 flex-col" aria-label="Conversation with Genie">
          <header className="flex items-center gap-3 border-b border-border px-4 py-3 sm:px-6">
            <span className="flex size-9 items-center justify-center rounded-full bg-primary text-primary-foreground">
              <Sparkles className="size-4" />
            </span>
            <div className="min-w-0 flex-1">
              <h1 className="font-display text-xl leading-tight">Genie</h1>
              <p className="truncate text-xs text-muted-foreground" data-testid="genie-mode">
                {mode
                  ? mode.mode === "llm"
                    ? `AI model: ${mode.model ?? "connected"}`
                    : mode.note
                      ? "Built-in planner (fallback mode)"
                      : "Built-in planner (no AI model configured on the server)"
                  : "Connecting"}
              </p>
            </div>
            <Button
              variant="ghost"
              size="sm"
              onClick={reset}
              disabled={clearChat.isPending || messages.length === 0}
              className="text-muted-foreground"
            >
              <RotateCcw className="size-3.5" />{" "}
              <span className="hidden sm:inline">New conversation</span>
            </Button>
            <Sheet>
              <SheetTrigger asChild>
                <Button
                  variant="outline"
                  size="sm"
                  className="lg:hidden"
                  aria-label={`Open cart, ${cartCount} items`}
                >
                  <ShoppingBag className="size-4" /> {cartCount}
                </Button>
              </SheetTrigger>
              <SheetContent side="right" className="w-80 p-0">
                <SheetTitle className="sr-only">Live cart</SheetTitle>
                <CartPanel />
              </SheetContent>
            </Sheet>
          </header>

          <div className="min-h-0 flex-1 overflow-y-auto px-4 py-6 sm:px-6" aria-live="polite">
            {history.isPending ? (
              <div className="space-y-4" aria-hidden="true">
                <div className="ml-auto h-10 w-1/2 animate-pulse rounded-lg bg-muted" />
                <div className="h-24 w-3/4 animate-pulse rounded-lg bg-muted" />
              </div>
            ) : messages.length === 0 ? (
              <div className="mx-auto flex h-full max-w-xl flex-col items-center justify-center text-center animate-fade">
                <p className="eyebrow">Your food companion</p>
                <h2 className="mt-3 text-3xl md:text-4xl">
                  What are you hungry for
                  {profile?.name && profile.name !== "Guest" && profile.name !== "Evaluation User"
                    ? `, ${profile.name.split(" ")[0]}`
                    : ""}
                  ?
                </h2>
                <p className="mt-3 text-sm leading-relaxed text-muted-foreground">
                  Ask in your own words. Genie searches the live menus in{" "}
                  {profile?.city ?? "your city"}, shows every step it takes, and never orders
                  without your yes.
                </p>
                <div className="mt-6 flex flex-wrap justify-center gap-2">
                  {STARTERS.map((starter) => (
                    <button
                      key={starter}
                      type="button"
                      onClick={() => void send(starter)}
                      className="rounded-full border border-border bg-background px-3.5 py-2 text-sm text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground"
                    >
                      {starter}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <ol className="mx-auto max-w-2xl space-y-5">
                {messages.map((message, index) => (
                  <li
                    key={message.key}
                    className={cn(
                      "flex animate-rise",
                      message.role === "user" ? "justify-end" : "justify-start",
                    )}
                    data-role={message.role}
                  >
                    {message.role === "user" ? (
                      <p className="max-w-[85%] whitespace-pre-wrap rounded-lg rounded-br-sm bg-primary px-4 py-2.5 text-[0.95rem] leading-relaxed text-primary-foreground">
                        {message.content}
                      </p>
                    ) : (
                      <div className="w-full max-w-[95%]">
                        <ToolTrace tools={message.tools} running={message.streaming} />
                        <div
                          className={cn(
                            "rounded-lg rounded-bl-sm border px-4 py-3",
                            message.failed
                              ? "border-destructive/30 bg-destructive/5 text-destructive"
                              : "border-border bg-background",
                          )}
                          data-testid="genie-reply"
                        >
                          {message.content ? (
                            <RichText text={message.content} />
                          ) : (
                            <span
                              className="inline-flex items-center gap-1 py-1.5 text-muted-foreground"
                              aria-label="Genie is thinking"
                            >
                              <span className="typing-dot" />
                              <span className="typing-dot [animation-delay:0.15s]" />
                              <span className="typing-dot [animation-delay:0.3s]" />
                            </span>
                          )}
                        </div>
                        {!message.streaming && message.suggestions.length > 0 ? (
                          <ul className="mt-2.5 grid gap-2.5 sm:grid-cols-2">
                            {message.suggestions.map((s) => (
                              <li
                                key={s.id}
                                className="flex gap-3 rounded-lg border border-border bg-background p-2.5"
                                data-testid="genie-suggestion"
                              >
                                <img
                                  src={dishImage(s.name)}
                                  alt=""
                                  loading="lazy"
                                  className="size-16 shrink-0 rounded-md object-cover"
                                />
                                <div className="min-w-0 flex-1">
                                  <p className="flex items-start gap-1.5 text-sm font-semibold leading-snug">
                                    <DietMark type={s.veg_type} className="mt-0.5" />
                                    <span className="min-w-0">{s.name}</span>
                                  </p>
                                  <p className="truncate text-xs text-muted-foreground">
                                    {s.restaurant_name}
                                  </p>
                                  <div className="mt-1 flex items-center gap-2 text-xs text-muted-foreground">
                                    <SpiceMeter level={s.spice_level} />
                                    {s.eta_minutes ? (
                                      <span className="inline-flex items-center gap-0.5">
                                        <Clock className="size-3" />
                                        {s.eta_minutes}m
                                      </span>
                                    ) : null}
                                  </div>
                                  <div className="mt-1.5 flex items-center justify-between">
                                    <span className="font-display text-base">
                                      {rupees(s.price)}
                                    </span>
                                    <AddControl dishId={s.id} name={s.name} compact />
                                  </div>
                                </div>
                              </li>
                            ))}
                          </ul>
                        ) : null}
                        {!message.streaming && index === lastIndex ? (
                          <div className="mt-2.5 flex flex-wrap gap-2">
                            {message.flags.awaiting_confirmation ? (
                              <>
                                <Button
                                  size="sm"
                                  onClick={() => void send("Yes, place the order")}
                                  disabled={busy}
                                >
                                  Yes, place the order
                                </Button>
                                <Button
                                  size="sm"
                                  variant="outline"
                                  onClick={() => void send("No, don't place it")}
                                  disabled={busy}
                                >
                                  Not now
                                </Button>
                              </>
                            ) : message.flags.requires_extra_confirmation ? (
                              <>
                                <Button
                                  size="sm"
                                  onClick={() => void send("Yes, continue with this large order")}
                                  disabled={busy}
                                >
                                  Yes, continue
                                </Button>
                                <Button
                                  size="sm"
                                  variant="outline"
                                  onClick={() => void send("No, don't place it")}
                                  disabled={busy}
                                >
                                  No, go back
                                </Button>
                              </>
                            ) : null}
                          </div>
                        ) : null}
                        {!message.streaming && message.flags.order_id ? (
                          <Button asChild size="sm" variant="outline" className="mt-2.5">
                            <Link
                              to="/orders/$orderId"
                              params={{ orderId: message.flags.order_id }}
                            >
                              Open order tracking
                            </Link>
                          </Button>
                        ) : null}
                      </div>
                    )}
                  </li>
                ))}
              </ol>
            )}
            <div ref={endRef} />
          </div>

          <form
            onSubmit={onSubmit}
            className="border-t border-border bg-background/60 px-4 py-3 sm:px-6"
          >
            <div className="mx-auto flex max-w-2xl items-end gap-2 rounded-lg border border-input bg-background p-1.5 focus-within:border-primary/60 focus-within:ring-3 focus-within:ring-ring/15">
              <label htmlFor="genie-input" className="sr-only">
                Message Genie
              </label>
              <textarea
                id="genie-input"
                rows={1}
                value={input}
                maxLength={2000}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={onKeyDown}
                placeholder="Ask for a dish, a cuisine, a budget…"
                className="max-h-32 min-h-10 flex-1 resize-none bg-transparent px-2.5 py-2 text-[0.95rem] outline-hidden placeholder:text-muted-foreground/80"
              />
              {busy ? (
                <Button
                  type="button"
                  size="icon"
                  variant="outline"
                  onClick={() => abortRef.current?.abort()}
                  aria-label="Stop"
                >
                  <Square className="size-3.5 fill-current" />
                </Button>
              ) : (
                <Button
                  type="submit"
                  size="icon"
                  disabled={!input.trim()}
                  aria-label="Send message"
                >
                  <ArrowUp className="size-4" />
                </Button>
              )}
            </div>
            <p className="mx-auto mt-1.5 max-w-2xl text-center text-[0.7rem] text-muted-foreground">
              Genie only uses real menu data and asks before every order. Enter to send, Shift+Enter
              for a new line.
            </p>
          </form>
        </section>

        <div className="hidden min-h-0 border-l border-border lg:block">
          <CartPanel />
        </div>
      </div>
    </div>
  );
}
