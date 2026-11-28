import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  AlertCircle,
  BookOpen,
  Calendar,
  History,
  MessageCircleHeart,
  Mic,
  MicOff,
  Plus,
  RefreshCw,
  RotateCcw,
  Send,
  ShieldAlert,
  Square,
  Users,
  Volume2,
  VolumeX,
} from "lucide-react";
import { AuthorizedImage } from "../components/AuthorizedImage";
import { useAuth } from "../context/AuthContext";
import {
  askMemoryQuestion,
  askMemoryVoice,
  fetchConversationHistory,
  repeatTurnSpeech,
} from "../services/conversation";
import type {
  ConversationSessionSummary,
  ConversationTurn,
  SpeechSynthesisPayload,
} from "../types/api";

interface BrowserSpeechRecognitionAlternative {
  transcript: string;
}

interface BrowserSpeechRecognitionResult {
  0: BrowserSpeechRecognitionAlternative;
  isFinal: boolean;
}

interface BrowserSpeechRecognitionEvent {
  results: ArrayLike<BrowserSpeechRecognitionResult>;
}

interface BrowserSpeechRecognition {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((event: BrowserSpeechRecognitionEvent) => void) | null;
  onerror: ((event: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

type BrowserSpeechRecognitionCtor = new () => BrowserSpeechRecognition;

function getSpeechRecognitionCtor(): BrowserSpeechRecognitionCtor | null {
  const win = window as unknown as {
    SpeechRecognition?: BrowserSpeechRecognitionCtor;
    webkitSpeechRecognition?: BrowserSpeechRecognitionCtor;
  };
  return win.SpeechRecognition || win.webkitSpeechRecognition || null;
}

const STARTER_PROMPTS = [
  "Who is in my family memories?",
  "Tell me about our family trip to Mysore.",
  "What special celebrations do we have recorded?",
  "Who visited or traveled with me?",
];

export function ConversationPage() {
  const { activePatient } = useAuth();
  const [sessions, setSessions] = useState<ConversationSessionSummary[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [turns, setTurns] = useState<ConversationTurn[]>([]);
  const [question, setQuestion] = useState("");
  const [autoSpeak, setAutoSpeak] = useState(true);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [speakingTurnId, setSpeakingTurnId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const audioElementRef = useRef<HTMLAudioElement | null>(null);
  const threadEndRef = useRef<HTMLDivElement | null>(null);

  const stopSpeaking = useCallback(() => {
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    if (audioElementRef.current) {
      audioElementRef.current.pause();
      audioElementRef.current.currentTime = 0;
      audioElementRef.current = null;
    }
    setIsSpeaking(false);
    setSpeakingTurnId(null);
  }, []);

  const playSpeechOutput = useCallback(
    (text: string, speech: SpeechSynthesisPayload | null | undefined, turnId: string) => {
      stopSpeaking();
      if (!speech || speech.mode === "unavailable") {
        if (speech?.message) {
          setStatusNotice(speech.message);
        }
        return;
      }

      if (speech.mode === "audio_bytes" && speech.audio_base64 && speech.mime_type) {
        try {
          const binary = atob(speech.audio_base64);
          const bytes = new Uint8Array(binary.length);
          for (let i = 0; i < binary.length; i += 1) {
            bytes[i] = binary.charCodeAt(i);
          }
          const blob = new Blob([bytes], { type: speech.mime_type });
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);
          audioElementRef.current = audio;
          setIsSpeaking(true);
          setSpeakingTurnId(turnId);
          audio.onended = () => {
            URL.revokeObjectURL(url);
            setIsSpeaking(false);
            setSpeakingTurnId(null);
          };
          audio.onerror = () => {
            URL.revokeObjectURL(url);
            setIsSpeaking(false);
            setSpeakingTurnId(null);
          };
          void audio.play().catch(() => {
            setIsSpeaking(false);
            setSpeakingTurnId(null);
          });
          return;
        } catch {
          // Fall back to browser speech synthesis below
        }
      }

      if ("speechSynthesis" in window) {
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.rate = 0.92;
        utterance.pitch = 1.0;
        utterance.onstart = () => {
          setIsSpeaking(true);
          setSpeakingTurnId(turnId);
        };
        utterance.onend = () => {
          setIsSpeaking(false);
          setSpeakingTurnId(null);
        };
        utterance.onerror = () => {
          setIsSpeaking(false);
          setSpeakingTurnId(null);
        };
        setIsSpeaking(true);
        setSpeakingTurnId(turnId);
        window.speechSynthesis.speak(utterance);
      } else {
        setStatusNotice("Speech playback is unavailable in this browser.");
      }
    },
    [stopSpeaking],
  );

  const loadHistory = useCallback(
    async (sessionId?: string) => {
      if (!activePatient) return;
      setLoadingHistory(true);
      setError(null);
      try {
        const res = await fetchConversationHistory(activePatient.id, sessionId);
        setSessions(res.sessions);
        if (res.active_session) {
          setActiveSessionId(res.active_session.id);
          setTurns(res.active_session.turns);
        } else {
          setActiveSessionId(null);
          setTurns([]);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load conversation history.");
      } finally {
        setLoadingHistory(false);
      }
    },
    [activePatient],
  );

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns]);

  useEffect(() => {
    return () => {
      stopSpeaking();
      if (recognitionRef.current) {
        recognitionRef.current.stop();
      }
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      }
    };
  }, [stopSpeaking]);

  const submitTextQuestion = useCallback(
    async (promptText: string) => {
      if (!activePatient || !promptText.trim() || submitting) return;
      setSubmitting(true);
      setError(null);
      setStatusNotice(null);
      try {
        const turn = await askMemoryQuestion(activePatient.id, {
          question: promptText.trim(),
          session_id: activeSessionId,
          speak: autoSpeak,
          top_k: 5,
        });
        setQuestion("");
        setActiveSessionId(turn.session_id);
        setTurns((prev) => [...prev, turn]);
        if (autoSpeak && turn.speech) {
          playSpeechOutput(turn.answer_text, turn.speech, turn.id);
        }
        const refreshed = await fetchConversationHistory(activePatient.id, turn.session_id);
        setSessions(refreshed.sessions);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not get memory response.");
      } finally {
        setSubmitting(false);
      }
    },
    [activePatient, activeSessionId, autoSpeak, playSpeechOutput, submitting],
  );

  const handleFormSubmit = async (e: FormEvent) => {
    e.preventDefault();
    await submitTextQuestion(question);
  };

  const stopMicrophoneCapture = useCallback(() => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
    if (recognitionRef.current) {
      recognitionRef.current.stop();
      recognitionRef.current = null;
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      mediaStreamRef.current = null;
    }
    setIsListening(false);
  }, []);

  const startBrowserSpeechFallback = useCallback(() => {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      setError(
        "Voice transcription requires backend GROQ_API_KEY or a browser supporting SpeechRecognition.",
      );
      setIsListening(false);
      return;
    }
    const recognition = new Ctor();
    recognition.lang = activePatient?.language_preference || "en-US";
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    recognitionRef.current = recognition;
    setIsListening(true);
    setStatusNotice("Listening using browser speech recognition...");

    recognition.onresult = (event) => {
      const transcript = event.results[0]?.[0]?.transcript?.trim();
      setIsListening(false);
      if (transcript) {
        void submitTextQuestion(transcript);
      }
    };
    recognition.onerror = () => {
      setIsListening(false);
      setError("Could not capture speech clearly. Please try again or type your question.");
    };
    recognition.onend = () => {
      setIsListening(false);
    };
    recognition.start();
  }, [activePatient?.language_preference, submitTextQuestion]);

  const handleToggleMicrophone = async () => {
    if (!activePatient) return;
    if (isListening) {
      stopMicrophoneCapture();
      return;
    }
    setError(null);
    setStatusNotice(null);
    stopSpeaking();

    if (typeof MediaRecorder !== "undefined" && navigator.mediaDevices?.getUserMedia) {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        mediaStreamRef.current = stream;
        const recorder = new MediaRecorder(stream);
        mediaRecorderRef.current = recorder;
        audioChunksRef.current = [];

        recorder.ondataavailable = (evt) => {
          if (evt.data.size > 0) {
            audioChunksRef.current.push(evt.data);
          }
        };

        recorder.onstop = async () => {
          stream.getTracks().forEach((track) => track.stop());
          mediaStreamRef.current = null;
          setIsListening(false);

          const blob = new Blob(audioChunksRef.current, {
            type: recorder.mimeType || "audio/webm",
          });
          if (blob.size === 0) return;

          setSubmitting(true);
          try {
            const turn = await askMemoryVoice(activePatient.id, {
              audioBlob: blob,
              filename: "question.webm",
              sessionId: activeSessionId,
              speak: autoSpeak,
            });
            setActiveSessionId(turn.session_id);
            setTurns((prev) => [...prev, turn]);
            if (autoSpeak && turn.speech) {
              playSpeechOutput(turn.answer_text, turn.speech, turn.id);
            }
            const refreshed = await fetchConversationHistory(activePatient.id, turn.session_id);
            setSessions(refreshed.sessions);
          } catch (err) {
            const msg = err instanceof Error ? err.message : "Voice question failed.";
            if (msg.toLowerCase().includes("speech-to-text")) {
              setStatusNotice(
                "Server STT is not configured; using browser speech recognition instead.",
              );
              startBrowserSpeechFallback();
            } else {
              setError(msg);
            }
          } finally {
            setSubmitting(false);
          }
        };

        setIsListening(true);
        setStatusNotice("Listening... Speak your memory question, then tap Stop Listening.");
        recorder.start();
        return;
      } catch {
        startBrowserSpeechFallback();
        return;
      }
    }

    startBrowserSpeechFallback();
  };

  const handleRepeatTurn = async (turn: ConversationTurn) => {
    if (!activePatient) return;
    setError(null);
    try {
      const res = await repeatTurnSpeech(activePatient.id, turn.id);
      playSpeechOutput(res.text, res.speech, turn.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to replay speech.");
    }
  };

  const handleStartNewConversation = () => {
    stopSpeaking();
    setActiveSessionId(null);
    setTurns([]);
    setQuestion("");
    setStatusNotice("Started a fresh conversation thread.");
  };

  if (!activePatient) {
    return (
      <section className="rounded-3xl border border-navy-700/70 bg-navy-850/85 p-10 text-center">
        <MessageCircleHeart className="mx-auto mb-3 h-10 w-10 text-violet-300" aria-hidden="true" />
        <h2 className="text-2xl font-bold text-white">Select an Active Patient First</h2>
        <p className="mx-auto mt-2 max-w-xl text-base text-slate-300">
          Choose a patient on the Patients tab before starting a grounded memory conversation.
        </p>
      </section>
    );
  }

  return (
    <div className="space-y-6">
      <section className="rounded-3xl border border-violet-400/25 bg-gradient-to-br from-navy-900 via-navy-850 to-navy-900 p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-widest text-violet-300">
              Memory Conversation Companion
            </p>
            <h2 className="mt-1 text-2xl font-bold text-white sm:text-3xl">
              Talk with {activePatient.preferred_name || activePatient.display_name}&apos;s Memories
            </h2>
            <p className="mt-1 text-sm text-slate-300">
              Every reply comes strictly from memories shared with the patient — never invented.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => setAutoSpeak((prev) => !prev)}
              className={`inline-flex min-h-11 items-center gap-2 rounded-xl border px-4 py-2 text-sm font-semibold transition ${
                autoSpeak
                  ? "border-violet-400/60 bg-violet-500/20 text-violet-100"
                  : "border-navy-700 bg-navy-900/70 text-slate-300"
              }`}
            >
              {autoSpeak ? (
                <Volume2 className="h-4 w-4" aria-hidden="true" />
              ) : (
                <VolumeX className="h-4 w-4" aria-hidden="true" />
              )}
              <span>{autoSpeak ? "Voice Replies On" : "Voice Replies Off"}</span>
            </button>

            {isSpeaking && (
              <button
                type="button"
                onClick={stopSpeaking}
                className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-rose-500 px-4 py-2 text-sm font-semibold text-white shadow-lg shadow-rose-950/50 transition hover:bg-rose-400"
              >
                <Square className="h-4 w-4 fill-current" aria-hidden="true" />
                <span>Stop Speaking</span>
              </button>
            )}

            <button
              type="button"
              onClick={handleStartNewConversation}
              className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-navy-700 bg-navy-900/80 px-4 py-2 text-sm font-semibold text-slate-200 transition hover:border-violet-400/50 hover:text-white"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              <span>New Chat</span>
            </button>
          </div>
        </div>

        {(isListening || isSpeaking || statusNotice) && (
          <div className="mt-4 flex flex-wrap items-center gap-3 rounded-2xl border border-violet-400/30 bg-navy-950/60 px-4 py-3 text-sm text-violet-100">
            {isListening && (
              <span className="inline-flex items-center gap-2 rounded-full bg-rose-500/20 px-3 py-1 font-semibold text-rose-200">
                <span className="h-2.5 w-2.5 animate-ping rounded-full bg-rose-400" />
                Listening...
              </span>
            )}
            {isSpeaking && (
              <span className="inline-flex items-center gap-2 rounded-full bg-violet-500/25 px-3 py-1 font-semibold text-violet-100">
                <Volume2 className="h-4 w-4 animate-pulse" aria-hidden="true" />
                Speaking response...
              </span>
            )}
            {statusNotice && <span className="text-slate-200">{statusNotice}</span>}
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="mt-4 flex items-center gap-3 rounded-2xl border border-rose-500/40 bg-rose-950/40 px-4 py-3 text-sm text-rose-100"
          >
            <AlertCircle className="h-5 w-5 shrink-0 text-rose-300" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}
      </section>

      <div className="grid gap-6 lg:grid-cols-[280px,1fr]">
        {/* Conversation History Sidebar */}
        <aside className="rounded-3xl border border-navy-700/70 bg-navy-900/80 p-5">
          <div className="flex items-center justify-between gap-2">
            <h3 className="inline-flex items-center gap-2 text-sm font-bold uppercase tracking-wider text-violet-200">
              <History className="h-4 w-4" aria-hidden="true" />
              <span>History</span>
            </h3>
            <button
              type="button"
              onClick={() => void loadHistory(activeSessionId ?? undefined)}
              disabled={loadingHistory}
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-navy-800 hover:text-white"
              aria-label="Refresh conversation history"
            >
              <RefreshCw
                className={`h-4 w-4 ${loadingHistory ? "animate-spin" : ""}`}
                aria-hidden="true"
              />
            </button>
          </div>

          <div className="mt-4 space-y-2">
            {sessions.length === 0 ? (
              <p className="rounded-2xl border border-navy-800 bg-navy-950/50 p-4 text-sm text-slate-400">
                No previous conversations yet. Ask a memory question to start.
              </p>
            ) : (
              sessions.map((session) => {
                const isSelected = session.id === activeSessionId;
                return (
                  <button
                    key={session.id}
                    type="button"
                    onClick={() => void loadHistory(session.id)}
                    className={`w-full rounded-2xl border p-3 text-left transition ${
                      isSelected
                        ? "border-violet-400/60 bg-violet-500/15 text-white"
                        : "border-navy-800 bg-navy-950/50 text-slate-300 hover:border-navy-600 hover:text-white"
                    }`}
                  >
                    <p className="line-clamp-2 text-sm font-semibold">{session.title}</p>
                    <p className="mt-1 text-xs text-slate-400">
                      {session.turn_count} {session.turn_count === 1 ? "exchange" : "exchanges"}
                    </p>
                  </button>
                );
              })
            )}
          </div>
        </aside>

        {/* Main Conversation Thread & Input */}
        <section className="flex min-h-[540px] flex-col justify-between rounded-3xl border border-navy-700/70 bg-navy-900/75 p-5 sm:p-6">
          <div className="space-y-6 overflow-y-auto pr-1">
            {turns.length === 0 ? (
              <div className="rounded-2xl border border-navy-800 bg-navy-950/60 p-6 text-center">
                <MessageCircleHeart
                  className="mx-auto mb-3 h-9 w-9 text-violet-300"
                  aria-hidden="true"
                />
                <h3 className="text-xl font-bold text-white">Ask About People, Places, or Events</h3>
                <p className="mx-auto mt-2 max-w-lg text-base text-slate-300">
                  Tap a gentle starter below, type your own question, or press the microphone to
                  speak.
                </p>
                <div className="mt-5 flex flex-wrap justify-center gap-2.5">
                  {STARTER_PROMPTS.map((starter) => (
                    <button
                      key={starter}
                      type="button"
                      onClick={() => void submitTextQuestion(starter)}
                      className="min-h-11 rounded-xl border border-violet-400/35 bg-violet-500/10 px-4 py-2 text-sm font-medium text-violet-100 transition hover:bg-violet-500/25"
                    >
                      {starter}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              turns.map((turn) => (
                <div key={turn.id} className="space-y-4">
                  {/* User question bubble */}
                  <div className="flex justify-end">
                    <div className="max-w-2xl rounded-2xl rounded-br-sm bg-violet-600/85 px-5 py-3.5 text-white shadow">
                      <div className="mb-1 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-violet-200">
                        <span>{turn.input_mode === "voice" ? "Voice Question" : "You Asked"}</span>
                      </div>
                      <p className="text-lg leading-relaxed">{turn.question_text}</p>
                    </div>
                  </div>

                  {/* Assistant grounded reply bubble */}
                  <div className="flex justify-start">
                    <div className="w-full max-w-3xl space-y-4 rounded-2xl rounded-bl-sm border border-navy-700/90 bg-navy-850/95 p-5 shadow">
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-xs font-bold uppercase tracking-wider text-violet-300">
                            Masthishq Companion
                          </span>
                          {turn.safety_flagged && (
                            <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/20 px-2.5 py-0.5 text-xs font-semibold text-amber-200">
                              <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                              Care Safety Guidance
                            </span>
                          )}
                          {turn.insufficient_evidence && (
                            <span className="rounded-full bg-slate-700/80 px-2.5 py-0.5 text-xs font-semibold text-slate-200">
                              Not Enough Verified Evidence
                            </span>
                          )}
                          {turn.hallucination_rejected && (
                            <span className="rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-xs font-semibold text-emerald-200">
                              Verified Safe Fallback
                            </span>
                          )}
                        </div>

                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => void handleRepeatTurn(turn)}
                            className="inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-violet-400/40 bg-violet-500/15 px-3 py-1.5 text-sm font-semibold text-violet-100 transition hover:bg-violet-500/30"
                          >
                            <RotateCcw className="h-4 w-4" aria-hidden="true" />
                            <span>
                              {speakingTurnId === turn.id && isSpeaking ? "Replay" : "Repeat"}
                            </span>
                          </button>
                          {speakingTurnId === turn.id && isSpeaking && (
                            <button
                              type="button"
                              onClick={stopSpeaking}
                              className="inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-rose-500 px-3 py-1.5 text-sm font-semibold text-white transition hover:bg-rose-400"
                            >
                              <Square className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
                              <span>Stop</span>
                            </button>
                          )}
                        </div>
                      </div>

                      <p className="text-lg leading-relaxed text-white">{turn.answer_text}</p>

                      {/* Memory Source Cards */}
                      {turn.sources.length > 0 && (
                        <div className="space-y-2.5 border-t border-navy-700/80 pt-4">
                          <p className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-300">
                            <BookOpen className="h-3.5 w-3.5 text-violet-300" aria-hidden="true" />
                            <span>Verified Memory Sources ({turn.sources.length})</span>
                          </p>
                          <div className="grid gap-3 sm:grid-cols-2">
                            {turn.sources.map((src) => (
                              <article
                                key={src.memory_id}
                                className="flex flex-col justify-between rounded-2xl border border-navy-700/80 bg-navy-950/75 p-4"
                              >
                                <div className="space-y-2">
                                  {src.primary_image_id && (
                                    <AuthorizedImage
                                      patientId={activePatient.id}
                                      memoryId={src.memory_id}
                                      imageId={src.primary_image_id}
                                      alt={src.title}
                                      className="h-32 w-full rounded-xl object-cover"
                                    />
                                  )}
                                  <div className="flex flex-wrap items-center justify-between gap-2">
                                    <h4 className="text-base font-bold text-white">{src.title}</h4>
                                    {src.category_name && (
                                      <span className="rounded-full bg-violet-500/20 px-2.5 py-0.5 text-xs font-medium text-violet-200">
                                        {src.category_name}
                                      </span>
                                    )}
                                  </div>
                                  <p className="line-clamp-3 text-sm leading-relaxed text-slate-300">
                                    {src.description}
                                  </p>
                                </div>

                                <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-slate-400">
                                  {(src.event_date || src.event_year || src.approximate_date_label) && (
                                    <span className="inline-flex items-center gap-1">
                                      <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                                      {src.event_date ||
                                        src.event_year ||
                                        src.approximate_date_label}
                                    </span>
                                  )}
                                  {src.related_people.length > 0 && (
                                    <span className="inline-flex items-center gap-1 text-violet-200">
                                      <Users className="h-3.5 w-3.5" aria-hidden="true" />
                                      {src.related_people.join(", ")}
                                    </span>
                                  )}
                                </div>
                              </article>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              ))
            )}
            <div ref={threadEndRef} />
          </div>

          {/* Input Bar */}
          <form onSubmit={handleFormSubmit} className="mt-6 border-t border-navy-800 pt-4">
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={() => void handleToggleMicrophone()}
                disabled={submitting}
                aria-label={isListening ? "Stop microphone listening" : "Start voice question"}
                className={`inline-flex min-h-12 items-center gap-2 rounded-2xl px-4 py-3 text-base font-semibold transition ${
                  isListening
                    ? "bg-rose-500 text-white shadow-lg shadow-rose-950/60 hover:bg-rose-400"
                    : "border border-violet-400/50 bg-violet-500/20 text-violet-100 hover:bg-violet-500/35"
                }`}
              >
                {isListening ? (
                  <>
                    <MicOff className="h-5 w-5" aria-hidden="true" />
                    <span>Stop</span>
                  </>
                ) : (
                  <>
                    <Mic className="h-5 w-5" aria-hidden="true" />
                    <span>Speak</span>
                  </>
                )}
              </button>

              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask a memory question (e.g., Who went to Mysore with me?)"
                disabled={submitting}
                className="min-h-12 flex-1 rounded-2xl border border-navy-700 bg-navy-950/90 px-4 py-3 text-base text-white placeholder:text-slate-400 focus:border-violet-400 focus:outline-none"
              />

              <button
                type="submit"
                disabled={submitting || !question.trim()}
                className="inline-flex min-h-12 items-center gap-2 rounded-2xl bg-violet-500 px-5 py-3 text-base font-semibold text-white transition hover:bg-violet-400 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Send className="h-5 w-5" aria-hidden="true" />
                <span>{submitting ? "Thinking..." : "Ask"}</span>
              </button>
            </div>
            <p className="mt-2 text-xs text-slate-400">
              Assistive companion only — Masthishq does not provide medical advice or diagnoses.
            </p>
          </form>
        </section>
      </div>
    </div>
  );
}
