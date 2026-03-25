/**
 * AIChat — BYOK AI analyst panel.
 *
 * Sends natural language queries to the AI engine sidecar.
 * Displays responses and applies map actions.
 */

import { useState, useCallback, useRef, useEffect } from "react";
import { queryAI } from "@/lib/api";
import { useMapContext } from "@/context/MapContext";

interface Message {
  role: "user" | "assistant";
  content: string;
}

export function AIChat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [provider, setProvider] = useState<"anthropic" | "openai">("anthropic");
  const [loading, setLoading] = useState(false);
  const [showKeyInput, setShowKeyInput] = useState(true);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const { viewState } = useMapContext();

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSend = useCallback(async () => {
    if (!input.trim() || !apiKey.trim()) return;

    const userMsg = input.trim();
    setMessages((prev) => [...prev, { role: "user", content: userMsg }]);
    setInput("");
    setLoading(true);

    try {
      const result = await queryAI(userMsg, apiKey, provider, {
        longitude: viewState.longitude,
        latitude: viewState.latitude,
        zoom: viewState.zoom,
      });
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: result.answer },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `Error: ${err instanceof Error ? err.message : "Failed to query AI"}`,
        },
      ]);
    } finally {
      setLoading(false);
    }
  }, [input, apiKey, provider, viewState]);

  return (
    <div className="ai-panel">
      <div className="ai-panel-header">
        <h3>AI Analyst</h3>
        <button
          onClick={() => setShowKeyInput(!showKeyInput)}
          style={{
            background: "none",
            border: "none",
            color: "var(--text-secondary)",
            cursor: "pointer",
            fontSize: 11,
          }}
        >
          {showKeyInput ? "Hide Key" : "API Key"}
        </button>
      </div>

      {showKeyInput && (
        <div style={{ padding: "8px 12px", borderBottom: "1px solid var(--panel-border)" }}>
          <div style={{ display: "flex", gap: 8, marginBottom: 6 }}>
            <select
              value={provider}
              onChange={(e) =>
                setProvider(e.target.value as "anthropic" | "openai")
              }
              style={{
                background: "rgba(255,255,255,0.06)",
                border: "1px solid var(--panel-border)",
                borderRadius: 4,
                color: "var(--text-primary)",
                fontSize: 12,
                padding: "4px 8px",
              }}
            >
              <option value="anthropic">Anthropic</option>
              <option value="openai">OpenAI</option>
            </select>
          </div>
          <input
            type="password"
            placeholder="Enter API key (never stored)"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            style={{
              width: "100%",
              padding: "6px 10px",
              background: "rgba(255,255,255,0.06)",
              border: "1px solid var(--panel-border)",
              borderRadius: 4,
              color: "var(--text-primary)",
              fontSize: 12,
            }}
          />
        </div>
      )}

      <div className="ai-messages">
        {messages.length === 0 && (
          <div
            style={{
              color: "var(--text-secondary)",
              fontSize: 12,
              textAlign: "center",
              padding: 16,
            }}
          >
            Ask about watersheds, streamflow, water quality, or any hydrologic
            question.
          </div>
        )}
        {messages.map((msg, i) => (
          <div key={i} className={`ai-message ${msg.role}`}>
            {msg.content}
          </div>
        ))}
        {loading && (
          <div className="ai-message assistant" style={{ opacity: 0.6 }}>
            Thinking...
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      <div className="ai-input">
        <input
          type="text"
          placeholder={
            apiKey ? "Ask a question..." : "Set API key above first"
          }
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleSend()}
          disabled={loading || !apiKey}
        />
        <button onClick={handleSend} disabled={loading || !apiKey}>
          Send
        </button>
      </div>
    </div>
  );
}
