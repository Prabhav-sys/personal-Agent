"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api } from "../../lib/api";

export default function ChatPage() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [listening, setListening] = useState(false);
  const [topicId, setTopicId] = useState("");
  const recognitionRef = useRef(null);
  const chatRef = useRef(null);

  useEffect(() => {
    if (chatRef.current) {
      chatRef.current.scrollTop = chatRef.current.scrollHeight;
    }
  }, [messages]);

  function speak(text) {
    if (!("speechSynthesis" in window)) return;
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.onend = () => {
      setMessages((prev) =>
        prev.map((msg) =>
          msg.content === text && msg.role === "assistant"
            ? { ...msg, audio_url: "played" }
            : msg
        )
      );
    };
    window.speechSynthesis.speak(utterance);
  }

  function startVoice() {
    const SpeechRecognitionClass =
      window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognitionClass) {
      setError("Your browser does not support voice input (SpeechRecognition).");
      return;
    }
    const recognition = new SpeechRecognitionClass();
    recognition.lang = "en-IN";
    recognition.interimResults = false;
    recognition.onstart = () => setListening(true);
    recognition.onend = () => setListening(false);
    recognition.onerror = (event) => {
      setListening(false);
      setError(`Voice input error: ${event.error}`);
    };
    recognition.onresult = (event) => {
      const transcript = Array.from(event.results)
        .map((result) => result[0].transcript)
        .join(" ");
      setInput(transcript);
    };
    recognitionRef.current = recognition;
    recognition.start();
  }

  function stopVoice() {
    if (recognitionRef.current) {
      recognitionRef.current.stop();
    }
    setListening(false);
  }

  async function send(message, withVoice = false) {
    const text = (message ?? input).trim();
    if (!text) return;
    setInput("");
    setBusy(true);
    setError("");
    setMessages((prev) => [...prev, { role: "user", content: text }]);
    try {
      const response = await api.chat.send({
        message: text,
        topic_id: topicId || undefined,
        include_tts: withVoice,
      });
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: response.message, audio_url: response.audio_url },
      ]);
      if (withVoice && response.audio_url) {
        speak(response.message);
      }
    } catch (err) {
      setError(err.message);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: `⚠️ ${err.message}` },
      ]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <div className="row">
        <Link href="/">← Back to dashboard</Link>
      </div>
      <h1>Editorial Copilot</h1>
      <p className="muted">
        Ask about your topics, research dossiers, and scripts. Use voice input
        and speak replies.
      </p>

      <div className="card">
        <label>Scope to a topic (optional)</label>
        <input
          placeholder="Paste a topic ID to ground the copilot"
          value={topicId}
          onChange={(e) => setTopicId(e.target.value)}
        />
        {error && <div className="error">{error}</div>}
      </div>

      <div className="card">
        <div className="chat-window" ref={chatRef}>
          {messages.length === 0 && (
            <p className="muted">
              Start by asking a question, e.g. “Summarize the dossier” or “Is
              this claim cited?”
            </p>
          )}
          {messages.map((msg, index) => (
            <div key={index} className={`msg ${msg.role}`}>
              {msg.content}
              {msg.audio_url === "played" && (
                <span className="muted" style={{ fontSize: 12 }}> · 🔊 spoken</span>
              )}
            </div>
          ))}
        </div>

        <div className="row" style={{ marginTop: 12 }}>
          <input
            className="grow"
            placeholder="Type a message…"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && send()}
          />
          <button onClick={() => send()} disabled={busy || !input.trim()}>
            {busy ? "…" : "Send"}
          </button>
          {!listening ? (
            <button className="secondary" onClick={startVoice}>
              🎤 Voice
            </button>
          ) : (
            <button className="secondary danger" onClick={stopVoice}>
              ⏹ Stop
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
