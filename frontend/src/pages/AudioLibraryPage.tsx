/**
 * AudioLibraryPage — Phase 08 Familiar Voice Messages patient interface.
 *
 * Accessible audio library with large controls:
 *  - Play / Pause / Resume
 *  - Volume slider
 *  - Repeat toggle
 *  - Stop
 *  - Recording description and related family member information
 */

import {
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  Play,
  Pause,
  Square,
  Repeat,
  Volume2,
  VolumeX,
  RefreshCw,
  Mic,
  User,
  AlertCircle,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  listVoiceMessages,
  fetchVoiceAudioUrl,
} from "../services/voiceMessages";
import type { VoiceMessage } from "../types/api";

export default function AudioLibraryPage() {
  const { activePatient } = useAuth();

  const [messages, setMessages] = useState<VoiceMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Playback state
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [paused, setPaused] = useState(false);
  const [volume, setVolume] = useState(1);
  const [muted, setMuted] = useState(false);
  const [repeat, setRepeat] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [loadingAudio, setLoadingAudio] = useState(false);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const blobUrlRef = useRef<string | null>(null);

  // ── load recordings ───────────────────────────────────────────────────────
  useEffect(() => {
    if (!activePatient) {
      setLoading(false);
      return;
    }
    setLoading(true);
    listVoiceMessages(activePatient.id, true)
      .then((resp) => {
        setMessages(resp.items);
        setLoading(false);
      })
      .catch(() => {
        setError("Could not load voice messages. Please try again.");
        setLoading(false);
      });
  }, [activePatient]);

  // ── cleanup audio on unmount ──────────────────────────────────────────────
  useEffect(
    () => () => {
      audioRef.current?.pause();
      if (blobUrlRef.current) URL.revokeObjectURL(blobUrlRef.current);
    },
    [],
  );

  // ── audio event wiring ────────────────────────────────────────────────────
  const wireAudioEvents = useCallback(
    (el: HTMLAudioElement) => {
      el.ontimeupdate = () => setCurrentTime(el.currentTime);
      el.ondurationchange = () => setDuration(el.duration || 0);
      el.onended = () => {
        if (repeat) {
          el.currentTime = 0;
          el.play();
        } else {
          setPlayingId(null);
          setPaused(false);
          setCurrentTime(0);
        }
      };
    },
    [repeat],
  );

  // ── play a recording ──────────────────────────────────────────────────────
  const handlePlay = useCallback(
    async (msg: VoiceMessage) => {
      if (!activePatient) return;

      // If already playing this one, toggle pause/resume
      if (playingId === msg.id) {
        if (paused) {
          audioRef.current?.play();
          setPaused(false);
        } else {
          audioRef.current?.pause();
          setPaused(true);
        }
        return;
      }

      // Stop previous
      audioRef.current?.pause();
      if (blobUrlRef.current) {
        URL.revokeObjectURL(blobUrlRef.current);
        blobUrlRef.current = null;
      }
      setPlayingId(msg.id);
      setPaused(false);
      setCurrentTime(0);
      setDuration(0);
      setLoadingAudio(true);

      try {
        const url = await fetchVoiceAudioUrl(activePatient.id, msg.id);
        blobUrlRef.current = url;
        const el = new Audio(url);
        el.volume = muted ? 0 : volume;
        audioRef.current = el;
        wireAudioEvents(el);
        await el.play();
        setLoadingAudio(false);
      } catch {
        setError("Could not play this recording. Please try again.");
        setPlayingId(null);
        setLoadingAudio(false);
      }
    },
    [activePatient, muted, paused, playingId, repeat, volume, wireAudioEvents],
  );

  const handleStop = useCallback(() => {
    audioRef.current?.pause();
    if (audioRef.current) audioRef.current.currentTime = 0;
    setPlayingId(null);
    setPaused(false);
    setCurrentTime(0);
  }, []);

  const handleVolumeChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const v = parseFloat(e.target.value);
      setVolume(v);
      setMuted(v === 0);
      if (audioRef.current) audioRef.current.volume = v;
    },
    [],
  );

  const toggleMute = useCallback(() => {
    const nextMuted = !muted;
    setMuted(nextMuted);
    if (audioRef.current) audioRef.current.volume = nextMuted ? 0 : volume;
  }, [muted, volume]);

  const handleSeek = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const t = parseFloat(e.target.value);
      setCurrentTime(t);
      if (audioRef.current) audioRef.current.currentTime = t;
    },
    [],
  );

  const formatTime = (s: number) =>
    isNaN(s)
      ? "0:00"
      : `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

  // ── render ────────────────────────────────────────────────────────────────
  if (!activePatient) {
    return (
      <div className="flex items-center justify-center min-h-96 text-slate-500 text-lg">
        No patient selected.
      </div>
    );
  }

  const playingMsg = messages.find((m) => m.id === playingId) ?? null;

  return (
    <div className="max-w-3xl mx-auto p-6 space-y-8">
      <div>
        <h1 className="text-3xl font-bold text-slate-800">Voice Messages</h1>
        <p className="text-slate-500 mt-1">
          Familiar voices from people who care about you,{" "}
          <strong>{activePatient.preferred_name}</strong>.
        </p>
      </div>

      {/* Now-playing card */}
      {playingMsg && (
        <div className="bg-violet-600 text-white rounded-3xl p-6 shadow-lg space-y-4">
          <div className="flex items-start gap-4">
            <div className="w-14 h-14 rounded-full bg-white/20 flex items-center justify-center shrink-0">
              <Volume2 className="w-7 h-7" />
            </div>
            <div className="min-w-0">
              <p className="text-xs text-violet-200 font-medium uppercase tracking-wide mb-0.5">
                Now playing
              </p>
              <h2 className="text-xl font-bold leading-tight truncate">
                {playingMsg.title}
              </h2>
              {playingMsg.recorded_by_name && (
                <p className="text-sm text-violet-200 mt-0.5">
                  From: {playingMsg.recorded_by_name}
                </p>
              )}
              {playingMsg.family_member && (
                <p className="text-sm text-violet-200">
                  {playingMsg.family_member.name}
                  {playingMsg.family_member.relationship
                    ? ` · ${playingMsg.family_member.relationship}`
                    : ""}
                </p>
              )}
            </div>
          </div>

          {/* Progress bar */}
          <div className="space-y-1">
            <input
              type="range"
              min={0}
              max={duration || 1}
              step={0.1}
              value={currentTime}
              onChange={handleSeek}
              className="w-full accent-white cursor-pointer h-2"
              aria-label="Playback position"
            />
            <div className="flex justify-between text-xs text-violet-200">
              <span>{formatTime(currentTime)}</span>
              <span>{formatTime(duration)}</span>
            </div>
          </div>

          {/* Large controls */}
          <div className="flex items-center justify-center gap-6">
            {/* Stop */}
            <button
              onClick={handleStop}
              className="w-14 h-14 rounded-full bg-white/20 hover:bg-white/30 flex items-center justify-center transition-all"
              aria-label="Stop"
            >
              <Square className="w-6 h-6" />
            </button>

            {/* Play / Pause */}
            <button
              onClick={() => handlePlay(playingMsg)}
              disabled={loadingAudio}
              className="w-20 h-20 rounded-full bg-white text-violet-600 flex items-center justify-center hover:bg-violet-50 shadow-lg transition-all disabled:opacity-60"
              aria-label={paused ? "Resume" : "Pause"}
            >
              {loadingAudio ? (
                <RefreshCw className="w-8 h-8 animate-spin" />
              ) : paused ? (
                <Play className="w-9 h-9" />
              ) : (
                <Pause className="w-8 h-8" />
              )}
            </button>

            {/* Repeat */}
            <button
              onClick={() => setRepeat((r) => !r)}
              className={`w-14 h-14 rounded-full flex items-center justify-center transition-all ${
                repeat
                  ? "bg-white text-violet-600"
                  : "bg-white/20 hover:bg-white/30 text-white"
              }`}
              aria-label={repeat ? "Repeat on" : "Repeat off"}
              aria-pressed={repeat}
            >
              <Repeat className="w-6 h-6" />
            </button>
          </div>

          {/* Volume */}
          <div className="flex items-center gap-3">
            <button
              onClick={toggleMute}
              className="text-violet-200 hover:text-white transition-colors"
              aria-label={muted ? "Unmute" : "Mute"}
            >
              {muted ? (
                <VolumeX className="w-5 h-5" />
              ) : (
                <Volume2 className="w-5 h-5" />
              )}
            </button>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={muted ? 0 : volume}
              onChange={handleVolumeChange}
              className="flex-1 accent-white cursor-pointer h-2"
              aria-label="Volume"
            />
          </div>

          {playingMsg.description && (
            <p className="text-sm text-violet-100 italic leading-relaxed">
              "{playingMsg.description}"
            </p>
          )}
        </div>
      )}

      {/* Loading / error states */}
      {loading && (
        <div className="flex items-center justify-center py-20">
          <RefreshCw className="w-8 h-8 animate-spin text-violet-400" />
        </div>
      )}

      {error && (
        <div className="flex items-center gap-2 text-rose-600 bg-rose-50 px-4 py-3 rounded-xl text-sm">
          <AlertCircle className="w-4 h-4 shrink-0" />
          {error}
        </div>
      )}

      {/* Recording list */}
      {!loading && messages.length === 0 && (
        <div className="text-center py-20 space-y-3">
          <Mic className="w-12 h-12 text-slate-200 mx-auto" />
          <p className="text-slate-400 text-lg font-medium">
            No voice messages yet
          </p>
          <p className="text-slate-400 text-sm">
            Ask a family member or caregiver to record a message for you.
          </p>
        </div>
      )}

      <div className="space-y-3">
        {messages.map((msg) => {
          const isActive = playingId === msg.id;
          return (
            <button
              key={msg.id}
              onClick={() => handlePlay(msg)}
              className={`w-full text-left rounded-3xl border p-5 flex items-center gap-4 transition-all group
                ${
                  isActive
                    ? "border-violet-300 bg-violet-50 shadow-sm"
                    : "border-slate-100 bg-white hover:border-violet-200 hover:bg-violet-50/40"
                }
              `}
              aria-label={`${isActive && !paused ? "Pause" : "Play"}: ${msg.title}`}
            >
              {/* Play/Pause icon */}
              <div
                className={`w-14 h-14 rounded-full flex items-center justify-center shrink-0 transition-all ${
                  isActive
                    ? "bg-violet-600 text-white"
                    : "bg-slate-100 text-slate-500 group-hover:bg-violet-100 group-hover:text-violet-600"
                }`}
              >
                {isActive && !paused && !loadingAudio ? (
                  <Pause className="w-6 h-6" />
                ) : isActive && loadingAudio ? (
                  <RefreshCw className="w-5 h-5 animate-spin" />
                ) : (
                  <Play className="w-6 h-6" />
                )}
              </div>

              {/* Info */}
              <div className="min-w-0 flex-1">
                <p
                  className={`font-semibold text-base leading-tight truncate ${
                    isActive ? "text-violet-700" : "text-slate-800"
                  }`}
                >
                  {msg.title}
                </p>

                {/* Family member / contributor */}
                <div className="flex items-center gap-2 mt-1 flex-wrap">
                  {msg.family_member && (
                    <span className="flex items-center gap-1 text-xs text-slate-500">
                      <User className="w-3 h-3" />
                      {msg.family_member.name}
                      {msg.family_member.relationship
                        ? ` · ${msg.family_member.relationship}`
                        : ""}
                    </span>
                  )}
                  {msg.recorded_by_name && !msg.family_member && (
                    <span className="text-xs text-slate-400">
                      From: {msg.recorded_by_name}
                    </span>
                  )}
                  {msg.duration_seconds != null && (
                    <span className="text-xs text-slate-400">
                      {formatTime(msg.duration_seconds)}
                    </span>
                  )}
                </div>

                {msg.description && (
                  <p className="text-xs text-slate-400 mt-1 line-clamp-2 leading-relaxed">
                    {msg.description}
                  </p>
                )}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
