import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  Bell,
  CalendarClock,
  CheckCircle2,
  Clock,
  Pause,
  Pill,
  Play,
  Plus,
  RefreshCw,
  Trash2,
  Users,
  Volume2,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  acknowledgeCompanionOccurrence,
  createCompanionReminder,
  deleteCompanionReminder,
  fetchCompanionDashboard,
  listCompanionHistory,
  listCompanionNotifications,
  listCompanionReminders,
  markCompanionNotificationRead,
  processCompanionReminders,
  snoozeCompanionOccurrence,
  updateCompanionReminder,
} from "../services/companion";
import type {
  CaregiverNotification,
  CompanionDashboard,
  CompanionOccurrence,
  CompanionReminder,
  CompanionReminderType,
  RecurrenceFrequency,
} from "../types/api";

export function CompanionPage() {
  const { user, activePatient } = useAuth();
  const [dashboard, setDashboard] = useState<CompanionDashboard | null>(null);
  const [reminders, setReminders] = useState<CompanionReminder[]>([]);
  const [history, setHistory] = useState<CompanionOccurrence[]>([]);
  const [notifications, setNotifications] = useState<CaregiverNotification[]>([]);
  const [nowClock, setNowClock] = useState(() => new Date());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ackFeedback, setAckFeedback] = useState<string | null>(null);

  // Caregiver form state
  const [showCreator, setShowCreator] = useState(false);
  const [title, setTitle] = useState("");
  const [reminderType, setReminderType] = useState<CompanionReminderType>("routine");
  const [instructions, setInstructions] = useState("");
  const [timezone, setTimezone] = useState(
    () => Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
  );
  const [frequency, setFrequency] = useState<RecurrenceFrequency>("daily");
  const [timeOfDay, setTimeOfDay] = useState("09:00");
  const [specificDate, setSpecificDate] = useState("");
  const [medName, setMedName] = useState("");
  const [medDosageNote, setMedDosageNote] = useState("");
  const [medInstructions, setMedInstructions] = useState("");
  const [apptLocation, setApptLocation] = useState("");
  const [apptAt, setApptAt] = useState("");
  const [visitorName, setVisitorName] = useState("");
  const [visitorRelation, setVisitorRelation] = useState("");
  const [visitAt, setVisitAt] = useState("");
  const [saving, setSaving] = useState(false);

  const isCaregiverOrAdmin = user?.role === "caregiver" || user?.role === "administrator";

  useEffect(() => {
    const timer = window.setInterval(() => setNowClock(new Date()), 30000);
    return () => window.clearInterval(timer);
  }, []);

  const loadCompanion = useCallback(async () => {
    if (!activePatient) return;
    setLoading(true);
    setError(null);
    try {
      const [dash, remList, hist, notifs] = await Promise.all([
        fetchCompanionDashboard(activePatient.id),
        listCompanionReminders(activePatient.id),
        listCompanionHistory(activePatient.id),
        listCompanionNotifications(activePatient.id),
      ]);
      setDashboard(dash);
      setReminders(remList);
      setHistory(hist);
      setNotifications(notifs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Daily Life Companion.");
    } finally {
      setLoading(false);
    }
  }, [activePatient]);

  useEffect(() => {
    void loadCompanion();
  }, [loadCompanion]);

  if (!activePatient) {
    return (
      <div className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-8 text-center text-slate-300">
        Select or create a patient profile to open Daily Life Companion.
      </div>
    );
  }

  const speakReminder = (occ: CompanionOccurrence) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const parts = [occ.reminder_title];
    if (occ.medication_detail) {
      parts.push(
        `Caregiver medication note for ${occ.medication_detail.medication_name}: ${occ.medication_detail.caregiver_instructions}`,
      );
    } else if (occ.instructions) {
      parts.push(occ.instructions);
    }
    const utterance = new SpeechSynthesisUtterance(parts.join(". "));
    utterance.rate = 0.9;
    window.speechSynthesis.speak(utterance);
  };

  const handleAcknowledge = async (occ: CompanionOccurrence) => {
    setError(null);
    setAckFeedback(null);
    try {
      const updated = await acknowledgeCompanionOccurrence(activePatient.id, occ.id);
      setAckFeedback(updated.acknowledgement_disclaimer);
      await loadCompanion();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to acknowledge reminder.");
    }
  };

  const handleSnooze = async (occ: CompanionOccurrence, minutes = 15) => {
    setError(null);
    try {
      await snoozeCompanionOccurrence(activePatient.id, occ.id, minutes);
      await loadCompanion();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to snooze reminder.");
    }
  };

  const handleProcessNow = async () => {
    setError(null);
    try {
      await processCompanionReminders(activePatient.id);
      await loadCompanion();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to process due reminders.");
    }
  };

  const handleCreateReminder = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await createCompanionReminder(activePatient.id, {
        title,
        instructions: instructions.trim() || undefined,
        reminder_type: reminderType,
        timezone,
        schedule: {
          frequency,
          time_of_day: timeOfDay.length === 5 ? `${timeOfDay}:00` : timeOfDay,
          days_of_week: [],
          specific_date: frequency === "once" && specificDate ? specificDate : undefined,
        },
        medication_detail:
          reminderType === "medication"
            ? {
                medication_name: medName,
                caregiver_dosage_note: medDosageNote.trim() || undefined,
                caregiver_instructions: medInstructions,
              }
            : undefined,
        appointment_detail:
          reminderType === "appointment" && apptLocation && apptAt
            ? {
                provider_or_location: apptLocation,
                appointment_at: new Date(apptAt).toISOString(),
              }
            : undefined,
        family_visit_detail:
          reminderType === "family_visit" && visitorName && visitAt
            ? {
                visitor_name: visitorName,
                relationship_label: visitorRelation.trim() || undefined,
                visit_at: new Date(visitAt).toISOString(),
              }
            : undefined,
      });
      setTitle("");
      setInstructions("");
      setMedName("");
      setMedDosageNote("");
      setMedInstructions("");
      setApptLocation("");
      setApptAt("");
      setVisitorName("");
      setVisitorRelation("");
      setVisitAt("");
      setShowCreator(false);
      await loadCompanion();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create reminder.");
    } finally {
      setSaving(false);
    }
  };

  const handleTogglePause = async (rem: CompanionReminder) => {
    setError(null);
    try {
      await updateCompanionReminder(activePatient.id, rem.id, { is_paused: !rem.is_paused });
      await loadCompanion();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update reminder.");
    }
  };

  const handleDeleteReminder = async (reminderId: string) => {
    setError(null);
    try {
      await deleteCompanionReminder(activePatient.id, reminderId);
      await loadCompanion();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to delete reminder.");
    }
  };

  const handleMarkRead = async (notifId: string) => {
    setError(null);
    try {
      await markCompanionNotificationRead(activePatient.id, notifId);
      await loadCompanion();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to mark notification read.");
    }
  };

  const formattedDate = nowClock.toLocaleDateString(undefined, {
    weekday: "long",
    year: "numeric",
    month: "long",
    day: "numeric",
  });
  const formattedTime = nowClock.toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
  });

  const currentReminder = dashboard?.current_reminder ?? null;

  return (
    <div className="space-y-8">
      {/* Patient Date & Time Header */}
      <section className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 shadow-xl sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-xs font-semibold tracking-wide text-violet-200 uppercase">
              Daily Life Companion · {dashboard?.timezone || "UTC"}
            </p>
            <h2 className="mt-1 text-3xl font-bold text-white">{formattedTime}</h2>
            <p className="text-base text-slate-200">{formattedDate}</p>
          </div>

          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={() => void handleProcessNow()}
              className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-navy-700 bg-navy-900 px-4 text-sm font-medium text-slate-200 hover:border-violet-400"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
              Check Due Reminders
            </button>
            {isCaregiverOrAdmin && (
              <button
                type="button"
                onClick={() => setShowCreator((prev) => !prev)}
                className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-violet-500 px-4 text-sm font-semibold text-white hover:bg-violet-400"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                Add Routine / Reminder
              </button>
            )}
          </div>
        </div>
      </section>

      {error && (
        <div
          role="alert"
          className="rounded-2xl border border-rose-400/40 bg-rose-500/15 px-5 py-4 text-sm text-rose-100"
        >
          {error}
        </div>
      )}

      {ackFeedback && (
        <div className="rounded-2xl border border-emerald-400/40 bg-emerald-500/15 px-5 py-4 text-sm text-emerald-100">
          {ackFeedback}
        </div>
      )}

      {/* Current Active Reminder Card */}
      <section className="rounded-3xl border border-violet-400/40 bg-navy-850 p-6 shadow-xl sm:p-8">
        <div className="mb-4 flex items-center gap-2.5">
          <Clock className="h-6 w-6 text-violet-300" aria-hidden="true" />
          <h3 className="text-xl font-bold text-white">Current Reminder</h3>
        </div>

        {!currentReminder ? (
          <div className="rounded-2xl border border-navy-700 bg-navy-900/80 p-6 text-base text-slate-300">
            No reminder is due right now. Enjoy a calm day.
          </div>
        ) : (
          <div className="space-y-5 rounded-2xl border border-violet-400/30 bg-navy-900/90 p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="rounded-full bg-violet-500/20 px-3.5 py-1 text-xs font-semibold capitalize text-violet-200">
                {currentReminder.reminder_type.replace(/_/g, " ")}
              </span>
              <span className="text-xs text-slate-300">
                Scheduled: {new Date(currentReminder.scheduled_for).toLocaleTimeString()}
              </span>
            </div>

            <h4 className="text-2xl font-bold text-white">{currentReminder.reminder_title}</h4>

            {currentReminder.medication_detail ? (
              <div className="space-y-2 rounded-xl border border-amber-400/35 bg-amber-500/10 p-4">
                <p className="flex items-center gap-2 text-sm font-semibold text-amber-100">
                  <Pill className="h-4 w-4" aria-hidden="true" />
                  Caregiver Medication Note: {currentReminder.medication_detail.medication_name}
                  {currentReminder.medication_detail.caregiver_dosage_note &&
                    ` (${currentReminder.medication_detail.caregiver_dosage_note})`}
                </p>
                <p className="text-base text-white">
                  {currentReminder.medication_detail.caregiver_instructions}
                </p>
                <p className="text-xs text-amber-200">
                  Entered explicitly by your caregiver. Masthishq does not prescribe or alter
                  medications.
                </p>
              </div>
            ) : (
              currentReminder.instructions && (
                <p className="text-base text-slate-200">{currentReminder.instructions}</p>
              )
            )}

            <div className="flex flex-wrap gap-3 pt-2">
              <button
                type="button"
                onClick={() => void handleAcknowledge(currentReminder)}
                className="inline-flex min-h-14 flex-1 items-center justify-center gap-2 rounded-2xl bg-violet-500 px-6 text-base font-semibold text-white shadow-md transition hover:bg-violet-400"
              >
                <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
                I&apos;ve Seen This
              </button>

              <button
                type="button"
                onClick={() => void handleSnooze(currentReminder, 15)}
                className="inline-flex min-h-14 items-center justify-center gap-2 rounded-2xl border border-navy-700 bg-navy-850 px-5 text-base font-semibold text-slate-100 hover:border-violet-400"
              >
                Snooze 15m
              </button>

              <button
                type="button"
                onClick={() => speakReminder(currentReminder)}
                className="inline-flex min-h-14 items-center justify-center gap-2 rounded-2xl border border-violet-400/40 bg-violet-500/15 px-5 text-base font-semibold text-violet-100 hover:bg-violet-500/25"
              >
                <Volume2 className="h-5 w-5" aria-hidden="true" />
                Play Voice
              </button>
            </div>
          </div>
        )}
      </section>

      {/* Caregiver Reminder Creator */}
      {isCaregiverOrAdmin && showCreator && (
        <section className="rounded-3xl border border-violet-400/35 bg-navy-850/95 p-6 shadow-xl sm:p-8">
          <h3 className="mb-4 text-xl font-semibold text-white">
            Configure Routine or Reminder
          </h3>
          <form onSubmit={(e) => void handleCreateReminder(e)} className="grid gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-slate-200">Category</span>
              <select
                value={reminderType}
                onChange={(e) => setReminderType(e.target.value as CompanionReminderType)}
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-white"
              >
                <option value="routine">Daily Routine</option>
                <option value="meal">Meal Reminder</option>
                <option value="hydration">Hydration Reminder</option>
                <option value="activity">Activity</option>
                <option value="medication">Medication (Caregiver-Entered Only)</option>
                <option value="appointment">Appointment</option>
                <option value="family_visit">Family Visit</option>
              </select>
            </label>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-slate-200">Title</span>
              <input
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Morning glass of water"
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-white"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-slate-200">Frequency</span>
              <select
                value={frequency}
                onChange={(e) => setFrequency(e.target.value as RecurrenceFrequency)}
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-white"
              >
                <option value="daily">Daily</option>
                <option value="weekdays">Weekdays (Mon–Fri)</option>
                <option value="weekly">Weekly</option>
                <option value="once">One-Time</option>
              </select>
            </label>

            <div className="grid grid-cols-2 gap-3">
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-slate-200">Time</span>
                <input
                  type="time"
                  required
                  value={timeOfDay}
                  onChange={(e) => setTimeOfDay(e.target.value)}
                  className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-white"
                />
              </label>

              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-slate-200">Timezone (IANA)</span>
                <input
                  type="text"
                  required
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  placeholder="Asia/Kolkata"
                  className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-white"
                />
              </label>
            </div>

            {frequency === "once" && (
              <label className="block space-y-1.5 sm:col-span-2">
                <span className="text-sm font-medium text-slate-200">Date</span>
                <input
                  type="date"
                  value={specificDate}
                  onChange={(e) => setSpecificDate(e.target.value)}
                  className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-white"
                />
              </label>
            )}

            {reminderType === "medication" && (
              <div className="grid gap-4 rounded-2xl border border-amber-400/35 bg-amber-500/10 p-4 sm:col-span-2 sm:grid-cols-2">
                <label className="block space-y-1.5">
                  <span className="text-sm font-medium text-amber-100">Medication Name</span>
                  <input
                    type="text"
                    required
                    value={medName}
                    onChange={(e) => setMedName(e.target.value)}
                    placeholder="Caregiver-entered medication name"
                    className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-white"
                  />
                </label>
                <label className="block space-y-1.5">
                  <span className="text-sm font-medium text-amber-100">
                    Caregiver Dosage Note (Optional)
                  </span>
                  <input
                    type="text"
                    value={medDosageNote}
                    onChange={(e) => setMedDosageNote(e.target.value)}
                    placeholder="Per prescription label"
                    className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-white"
                  />
                </label>
                <label className="block space-y-1.5 sm:col-span-2">
                  <span className="text-sm font-medium text-amber-100">
                    Explicit Caregiver Instructions (Required)
                  </span>
                  <textarea
                    required
                    minLength={3}
                    rows={2}
                    value={medInstructions}
                    onChange={(e) => setMedInstructions(e.target.value)}
                    placeholder="Enter exact caregiver instructions from the care plan."
                    className="w-full rounded-xl border border-navy-700 bg-navy-950 p-3 text-white"
                  />
                </label>
              </div>
            )}

            {reminderType === "appointment" && (
              <div className="grid gap-4 sm:col-span-2 sm:grid-cols-2">
                <label className="block space-y-1.5">
                  <span className="text-sm font-medium text-slate-200">Provider / Location</span>
                  <input
                    type="text"
                    required
                    value={apptLocation}
                    onChange={(e) => setApptLocation(e.target.value)}
                    placeholder="Community Clinic"
                    className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-white"
                  />
                </label>
                <label className="block space-y-1.5">
                  <span className="text-sm font-medium text-slate-200">Appointment Date & Time</span>
                  <input
                    type="datetime-local"
                    required
                    value={apptAt}
                    onChange={(e) => setApptAt(e.target.value)}
                    className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-white"
                  />
                </label>
              </div>
            )}

            {reminderType === "family_visit" && (
              <div className="grid gap-4 sm:col-span-2 sm:grid-cols-3">
                <label className="block space-y-1.5">
                  <span className="text-sm font-medium text-slate-200">Visitor Name</span>
                  <input
                    type="text"
                    required
                    value={visitorName}
                    onChange={(e) => setVisitorName(e.target.value)}
                    placeholder="Rahul"
                    className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-white"
                  />
                </label>
                <label className="block space-y-1.5">
                  <span className="text-sm font-medium text-slate-200">Relationship</span>
                  <input
                    type="text"
                    value={visitorRelation}
                    onChange={(e) => setVisitorRelation(e.target.value)}
                    placeholder="Son"
                    className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-white"
                  />
                </label>
                <label className="block space-y-1.5">
                  <span className="text-sm font-medium text-slate-200">Visit Date & Time</span>
                  <input
                    type="datetime-local"
                    required
                    value={visitAt}
                    onChange={(e) => setVisitAt(e.target.value)}
                    className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-white"
                  />
                </label>
              </div>
            )}

            <label className="block space-y-1.5 sm:col-span-2">
              <span className="text-sm font-medium text-slate-200">Gentle Prompt / Notes</span>
              <input
                type="text"
                value={instructions}
                onChange={(e) => setInstructions(e.target.value)}
                placeholder="Drink a warm cup of water in the kitchen."
                className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-white"
              />
            </label>

            <div className="sm:col-span-2">
              <button
                type="submit"
                disabled={saving}
                className="min-h-12 rounded-xl bg-violet-500 px-6 text-sm font-semibold text-white hover:bg-violet-400 disabled:opacity-60"
              >
                {saving ? "Saving..." : "Save Reminder"}
              </button>
            </div>
          </form>
        </section>
      )}

      {/* Today's Activities & Upcoming Appointments / Visits */}
      <section className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-4 rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6">
          <div className="flex items-center gap-2.5">
            <CalendarClock className="h-5 w-5 text-violet-300" aria-hidden="true" />
            <h3 className="text-lg font-semibold text-white">Today&apos;s Activities</h3>
          </div>
          {!dashboard || dashboard.todays_activities.length === 0 ? (
            <p className="text-sm text-slate-400">No daily activities scheduled yet.</p>
          ) : (
            <div className="space-y-3">
              {dashboard.todays_activities.map((item) => (
                <div
                  key={item.id}
                  className="rounded-2xl border border-navy-700 bg-navy-900/90 p-4"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-white">{item.title}</span>
                    <span className="rounded-full bg-violet-500/15 px-2.5 py-0.5 text-xs capitalize text-violet-200">
                      {item.reminder_type}
                    </span>
                  </div>
                  {item.schedules[0] && (
                    <p className="mt-1 text-xs text-slate-300">
                      {item.schedules[0].time_of_day.slice(0, 5)} · {item.schedules[0].frequency} (
                      {item.timezone})
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="space-y-4 rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6">
          <div className="flex items-center gap-2.5">
            <Users className="h-5 w-5 text-violet-300" aria-hidden="true" />
            <h3 className="text-lg font-semibold text-white">
              Upcoming Appointments & Family Visits
            </h3>
          </div>
          {!dashboard ||
          (dashboard.upcoming_appointments.length === 0 &&
            dashboard.upcoming_visits.length === 0) ? (
            <p className="text-sm text-slate-400">No upcoming appointments or visits scheduled.</p>
          ) : (
            <div className="space-y-3">
              {dashboard.upcoming_appointments.map((appt) => (
                <div
                  key={appt.id}
                  className="rounded-2xl border border-navy-700 bg-navy-900/90 p-4"
                >
                  <p className="font-semibold text-white">{appt.title}</p>
                  {appt.appointment_detail && (
                    <p className="text-xs text-violet-200">
                      {appt.appointment_detail.provider_or_location} ·{" "}
                      {new Date(appt.appointment_detail.appointment_at).toLocaleString()}
                    </p>
                  )}
                </div>
              ))}
              {dashboard.upcoming_visits.map((visit) => (
                <div
                  key={visit.id}
                  className="rounded-2xl border border-navy-700 bg-navy-900/90 p-4"
                >
                  <p className="font-semibold text-white">{visit.title}</p>
                  {visit.family_visit_detail && (
                    <p className="text-xs text-emerald-200">
                      Visitor: {visit.family_visit_detail.visitor_name} ·{" "}
                      {new Date(visit.family_visit_detail.visit_at).toLocaleString()}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* Caregiver Schedule Review, Notifications & History */}
      {isCaregiverOrAdmin && (
        <section className="space-y-6 rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 sm:p-8">
          <h3 className="text-xl font-semibold text-white">
            Caregiver Management & Notifications
          </h3>

          {notifications.length > 0 && (
            <div className="space-y-2">
              <p className="flex items-center gap-2 text-sm font-semibold text-amber-200">
                <Bell className="h-4 w-4" aria-hidden="true" />
                Caregiver Alerts ({notifications.filter((n) => n.delivery_status !== "read").length}{" "}
                unread)
              </p>
              {notifications.map((notif) => (
                <div
                  key={notif.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-navy-700 bg-navy-900 p-3.5 text-sm"
                >
                  <div>
                    <p className="font-semibold text-white">{notif.title}</p>
                    <p className="text-xs text-slate-300">{notif.message}</p>
                  </div>
                  {notif.delivery_status !== "read" ? (
                    <button
                      type="button"
                      onClick={() => void handleMarkRead(notif.id)}
                      className="min-h-9 rounded-lg border border-violet-400/40 bg-violet-500/15 px-3 text-xs font-semibold text-violet-100"
                    >
                      Mark Read
                    </button>
                  ) : (
                    <span className="text-xs text-slate-400">Read</span>
                  )}
                </div>
              ))}
            </div>
          )}

          <div className="space-y-2">
            <p className="text-sm font-semibold text-slate-200">Configured Schedules</p>
            {reminders.map((rem) => (
              <div
                key={rem.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-navy-700 bg-navy-900/90 p-3.5 text-sm"
              >
                <div>
                  <p className="font-semibold text-white">
                    {rem.title}{" "}
                    {rem.is_paused && (
                      <span className="ml-2 rounded bg-amber-500/20 px-2 py-0.5 text-xs text-amber-200">
                        Paused
                      </span>
                    )}
                  </p>
                  <p className="text-xs text-slate-300">
                    {rem.reminder_type} · {rem.timezone}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void handleTogglePause(rem)}
                    className="inline-flex min-h-9 items-center gap-1 rounded-lg border border-navy-700 bg-navy-950 px-3 text-xs font-medium text-slate-200"
                  >
                    {rem.is_paused ? (
                      <>
                        <Play className="h-3.5 w-3.5" aria-hidden="true" />
                        Resume
                      </>
                    ) : (
                      <>
                        <Pause className="h-3.5 w-3.5" aria-hidden="true" />
                        Pause
                      </>
                    )}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDeleteReminder(rem.id)}
                    className="inline-flex min-h-9 items-center gap-1 rounded-lg border border-rose-400/30 bg-rose-500/10 px-3 text-xs font-medium text-rose-200"
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    Delete
                  </button>
                </div>
              </div>
            ))}
          </div>

          {history.length > 0 && (
            <div className="space-y-2 border-t border-navy-700/70 pt-4">
              <p className="text-sm font-semibold text-slate-200">Reminder History</p>
              {history.slice(0, 10).map((occ) => (
                <div
                  key={occ.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-navy-700/60 bg-navy-900/60 px-4 py-2 text-xs"
                >
                  <span className="font-medium text-white">{occ.reminder_title}</span>
                  <span className="capitalize text-violet-200">{occ.status}</span>
                  <span className="text-slate-400">
                    {new Date(occ.scheduled_for).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
