import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";
import {
  BookOpen,
  Calendar,
  Clock,
  ImagePlus,
  Link2,
  Plus,
  Search,
  Sparkles,
  Users,
  Volume2,
  X,
} from "lucide-react";
import { AuthorizedImage } from "../components/AuthorizedImage";
import { useAuth } from "../context/AuthContext";
import { fetchBackendHealth } from "../services/health";
import {
  createMemory,
  fetchPatientTimeline,
  linkPhotographToMemory,
  listMemoryCategories,
  listPhotographs,
  narrateMemory,
  uploadPhotograph,
  updatePhotograph,
} from "../services/memories";
import { createFamilyMember, listFamilyMembers } from "../services/patients";
import { enrollExistingMemoryPhotograph } from "../services/people";
import type {
  FamilyMember,
  MemoryCategory,
  MemoryImage,
  MemoryNarrationResponse,
  MemoryRecord,
  TimelineResponse,
} from "../types/api";

function formatMemoryDate(memory: MemoryRecord): string {
  if (memory.event_date) return memory.event_date;
  if (memory.approximate_date_label) return memory.approximate_date_label;
  if (memory.event_year) return `Around ${memory.event_year}`;
  return "Date unknown";
}

export function MemoryLanePage() {
  const { user, activePatient } = useAuth();
  const [timeline, setTimeline] = useState<TimelineResponse | null>(null);
  const [categories, setCategories] = useState<MemoryCategory[]>([]);
  const [familyMembers, setFamilyMembers] = useState<FamilyMember[]>([]);
  const [photographs, setPhotographs] = useState<MemoryImage[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [faceRecognitionDemoMode, setFaceRecognitionDemoMode] = useState(false);

  // Timeline controls & filters
  const [groupBy, setGroupBy] = useState<"year" | "event" | "chronological">("year");
  const [order, setOrder] = useState<"desc" | "asc">("desc");
  const [searchQuery, setSearchQuery] = useState("");
  const [categorySlug, setCategorySlug] = useState("");
  const [personFilter, setPersonFilter] = useState("");
  const [includeUnknownDates, setIncludeUnknownDates] = useState(true);

  // Detail & narration state
  const [selectedMemory, setSelectedMemory] = useState<MemoryRecord | null>(null);
  const [narration, setNarration] = useState<MemoryNarrationResponse | null>(null);
  const [narrating, setNarrating] = useState(false);

  // Caregiver panels
  const [showCreateMemory, setShowCreateMemory] = useState(false);
  const [showPhotoStudio, setShowPhotoStudio] = useState(false);

  // Create memory form
  const [newTitle, setNewTitle] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newCategory, setNewCategory] = useState("family");
  const [newPrecision, setNewPrecision] = useState<"exact" | "approximate" | "unknown">("exact");
  const [newDate, setNewDate] = useState("");
  const [newYear, setNewYear] = useState("");
  const [newApproxLabel, setNewApproxLabel] = useState("");
  const [newEventGroup, setNewEventGroup] = useState("");
  const [selectedMemberIds, setSelectedMemberIds] = useState<string[]>([]);
  const [newPeopleNames, setNewPeopleNames] = useState("");
  const [savingMemory, setSavingMemory] = useState(false);

  // Family member quick-add
  const [memberName, setMemberName] = useState("");
  const [memberRelation, setMemberRelation] = useState("");

  // Photograph upload & linking
  const [photoFile, setPhotoFile] = useState<File | null>(null);
  const [photoCaption, setPhotoCaption] = useState("");
  const [photoDescription, setPhotoDescription] = useState("");
  const [photoTakenDate, setPhotoTakenDate] = useState("");
  const [photoTakenLabel, setPhotoTakenLabel] = useState("");
  const [photoTargetMemoryId, setPhotoTargetMemoryId] = useState("");
  const [photoMemberIds, setPhotoMemberIds] = useState<string[]>([]);
  const [uploadingPhoto, setUploadingPhoto] = useState(false);
  const [photoUploadSuccess, setPhotoUploadSuccess] = useState<string | null>(null);
  const photoInputRef = useRef<HTMLInputElement | null>(null);
  const [linkTargets, setLinkTargets] = useState<Record<string, string>>({});
  const [taggingPhotographId, setTaggingPhotographId] = useState<string | null>(null);
  const [enrollingPhotographKey, setEnrollingPhotographKey] = useState<string | null>(null);
  const [photographEnrollmentResults, setPhotographEnrollmentResults] = useState<
    Record<string, string>
  >({});

  const isCaregiverOrAdmin = user?.role === "caregiver" || user?.role === "administrator";

  const loadData = useCallback(async () => {
    if (!activePatient) return;
    setLoading(true);
    setError(null);
    try {
      const [tl, cats, members, photos] = await Promise.all([
        fetchPatientTimeline(activePatient.id, {
          group_by: groupBy,
          order,
          q: searchQuery.trim() || undefined,
          category: categorySlug || undefined,
          person: personFilter.trim() || undefined,
          include_unknown_dates: includeUnknownDates,
          include_unverified: isCaregiverOrAdmin,
        }),
        listMemoryCategories(),
        listFamilyMembers(activePatient.id),
        listPhotographs(activePatient.id),
      ]);
      setTimeline(tl);
      setCategories(cats);
      setFamilyMembers(members);
      setPhotographs(photos);

      if (selectedMemory) {
        const updated = tl.groups
          .flatMap((g) => g.memories)
          .find((m) => m.id === selectedMemory.id);
        if (updated) setSelectedMemory(updated);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Memory Lane.");
    } finally {
      setLoading(false);
    }
  }, [
    activePatient,
    groupBy,
    order,
    searchQuery,
    categorySlug,
    personFilter,
    includeUnknownDates,
    isCaregiverOrAdmin,
    user,
    selectedMemory,
  ]);

  useEffect(() => {
    void loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activePatient, groupBy, order, categorySlug, includeUnknownDates]);

  useEffect(() => {
    const controller = new AbortController();
    void fetchBackendHealth(controller.signal)
      .then((health) => setFaceRecognitionDemoMode(health.face_recognition_demo_mode))
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : "Unable to load recognition settings.");
        }
      });
    return () => controller.abort();
  }, []);

  if (!activePatient) {
    return (
      <div className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-8 text-center text-slate-300">
        Select or create a patient profile to open Memory Lane.
      </div>
    );
  }

  const allTimelineMemories = timeline?.groups.flatMap((g) => g.memories) ?? [];

  const handleFilterSubmit = (event: FormEvent) => {
    event.preventDefault();
    void loadData();
  };

  const handleCreateMemory = async (event: FormEvent) => {
    event.preventDefault();
    setSavingMemory(true);
    setError(null);
    try {
      await createMemory(activePatient.id, {
        title: newTitle,
        description: newDesc,
        category_slug: newCategory,
        date_precision: newPrecision,
        event_date: newPrecision === "exact" && newDate ? newDate : null,
        event_year: newYear ? Number(newYear) : null,
        approximate_date_label: newApproxLabel.trim() || null,
        event_group: newEventGroup.trim() || null,
        family_member_ids: selectedMemberIds,
        related_people_names: newPeopleNames
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      });
      setNewTitle("");
      setNewDesc("");
      setNewDate("");
      setNewYear("");
      setNewApproxLabel("");
      setNewEventGroup("");
      setSelectedMemberIds([]);
      setNewPeopleNames("");
      setShowCreateMemory(false);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create memory.");
    } finally {
      setSavingMemory(false);
    }
  };

  const handleAddFamilyMember = async () => {
    if (!memberName.trim() || !memberRelation.trim()) return;
    setError(null);
    try {
      await createFamilyMember(activePatient.id, {
        full_name: memberName.trim(),
        relationship_to_patient: memberRelation.trim(),
      });
      setMemberName("");
      setMemberRelation("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to add family member.");
    }
  };

  const handlePhotoUpload = async (event: FormEvent) => {
    event.preventDefault();
    if (!photoFile) return;
    setUploadingPhoto(true);
    setError(null);
    try {
      await uploadPhotograph(activePatient.id, {
        file: photoFile,
        memoryId: photoTargetMemoryId || undefined,
        caption: photoCaption.trim() || undefined,
        description: photoDescription.trim() || undefined,
        takenDate: photoTakenDate || undefined,
        takenDateLabel: photoTakenLabel.trim() || undefined,
        familyMemberIds: photoMemberIds,
      });
      setPhotoFile(null);
      setPhotoCaption("");
      setPhotoDescription("");
      setPhotoTakenDate("");
      setPhotoTakenLabel("");
      setPhotoTargetMemoryId("");
      setPhotoMemberIds([]);
      if (photoInputRef.current) photoInputRef.current.value = "";
      await loadData();
      setPhotoUploadSuccess("Photo uploaded successfully and added to the patient library.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Photograph upload failed.");
    } finally {
      setUploadingPhoto(false);
    }
  };

  const handleLinkPhoto = async (imageId: string) => {
    const targetMemoryId = linkTargets[imageId];
    if (!targetMemoryId) return;
    setError(null);
    try {
      await linkPhotographToMemory(activePatient.id, imageId, targetMemoryId);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to link photograph.");
    }
  };

  const handleEnrollPhotograph = async (
    imageId: string,
    familyMemberId: string,
  ) => {
    const key = `${imageId}:${familyMemberId}`;
    setEnrollingPhotographKey(key);
    setError(null);
    setPhotographEnrollmentResults((results) => {
      const { [key]: _previousResult, ...remaining } = results;
      return remaining;
    });
    try {
      const person = await enrollExistingMemoryPhotograph(
        activePatient.id,
        familyMemberId,
        imageId,
      );
      setPhotographEnrollmentResults((results) => ({
        ...results,
        [key]: `Added to ${person.full_name}'s recognition profile (${person.embedding_count} enrolled photo${person.embedding_count === 1 ? "" : "s"}).`,
      }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not enroll this photograph.");
    } finally {
      setEnrollingPhotographKey(null);
    }
  };

  const handleTogglePhotographTag = async (
    photograph: MemoryImage,
    familyMemberId: string,
  ) => {
    const currentIds = photograph.tagged_family_members.map((person) => person.id);
    const family_member_ids = currentIds.includes(familyMemberId)
      ? currentIds.filter((id) => id !== familyMemberId)
      : [...currentIds, familyMemberId];
    setTaggingPhotographId(photograph.id);
    setError(null);
    try {
      await updatePhotograph(activePatient.id, photograph.id, { family_member_ids });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not tag this photograph.");
    } finally {
      setTaggingPhotographId(null);
    }
  };

  const handleNarrate = async (memory: MemoryRecord) => {
    setNarrating(true);
    setNarration(null);
    setError(null);
    try {
      const res = await narrateMemory(activePatient.id, memory.id);
      setNarration(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to generate narration.");
    } finally {
      setNarrating(false);
    }
  };

  const handleSpeakNarration = (text: string) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = 0.92;
    window.speechSynthesis.speak(utterance);
  };

  const toggleId = (list: string[], id: string, setter: (next: string[]) => void) => {
    setter(list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);
  };

  return (
    <div className="space-y-8">
      {/* Header & Caregiver Actions */}
      <section className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 shadow-xl sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-xs font-semibold tracking-wide text-violet-200 uppercase">
              Memory Lane · Life Story Timeline
            </p>
            <h2 className="mt-1 text-2xl font-bold text-white sm:text-3xl">
              {activePatient.preferred_name || activePatient.display_name}&apos;s Memories
            </h2>
            <p className="mt-1 text-sm text-slate-300">
              Family memories organized by year and life event.
            </p>
          </div>

          {isCaregiverOrAdmin && (
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() => {
                  setShowCreateMemory((prev) => !prev);
                  setShowPhotoStudio(false);
                }}
                className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-violet-500 px-4 text-sm font-semibold text-white transition hover:bg-violet-400"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                Add Memory
              </button>
              <button
                type="button"
                onClick={() => {
                  setShowPhotoStudio((prev) => !prev);
                  setShowCreateMemory(false);
                }}
                className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-violet-400/40 bg-violet-500/15 px-4 text-sm font-semibold text-violet-100 transition hover:bg-violet-500/25"
              >
                <ImagePlus className="h-4 w-4" aria-hidden="true" />
                Photographs ({photographs.length})
              </button>
            </div>
          )}
        </div>

        {/* Search, Grouping & Category Filters */}
        <form onSubmit={handleFilterSubmit} className="mt-6 space-y-4">
          <div className="grid gap-3 md:grid-cols-6">
            <div className="relative md:col-span-3">
              <Search
                className="pointer-events-none absolute top-3.5 left-3.5 h-5 w-5 text-slate-400"
                aria-hidden="true"
              />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search memories, places, or stories..."
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 pr-4 pl-11 text-sm text-white placeholder:text-slate-500 focus:border-violet-400 focus:outline-none"
              />
            </div>

            <input
              type="text"
              value={personFilter}
              onChange={(e) => setPersonFilter(e.target.value)}
              placeholder="Filter by person (e.g. Rahul)"
              className="min-h-12 rounded-xl border border-navy-700 bg-navy-950 px-4 text-sm text-white placeholder:text-slate-500 focus:border-violet-400 focus:outline-none md:col-span-2"
            />

            <button
              type="submit"
              className="min-h-12 rounded-xl bg-violet-500 px-5 text-sm font-semibold text-white hover:bg-violet-400"
            >
              Apply Search
            </button>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => setCategorySlug("")}
                className={`min-h-10 rounded-full px-4 text-xs font-semibold transition ${
                  categorySlug === ""
                    ? "bg-violet-500 text-white"
                    : "border border-navy-700 bg-navy-900 text-slate-300 hover:border-violet-400"
                }`}
              >
                All Categories
              </button>
              {categories.map((cat) => (
                <button
                  key={cat.id}
                  type="button"
                  onClick={() => setCategorySlug(cat.slug)}
                  className={`min-h-10 rounded-full px-4 text-xs font-semibold transition ${
                    categorySlug === cat.slug
                      ? "bg-violet-500 text-white"
                      : "border border-navy-700 bg-navy-900 text-slate-300 hover:border-violet-400"
                  }`}
                >
                  {cat.name}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <select
                value={groupBy}
                onChange={(e) => setGroupBy(e.target.value as "year" | "event" | "chronological")}
                aria-label="Timeline grouping"
                className="min-h-10 rounded-xl border border-navy-700 bg-navy-950 px-3 text-xs font-medium text-white"
              >
                <option value="year">Group by Year</option>
                <option value="event">Group by Event</option>
                <option value="chronological">Flat Timeline</option>
              </select>

              <select
                value={order}
                onChange={(e) => setOrder(e.target.value as "desc" | "asc")}
                aria-label="Timeline sort order"
                className="min-h-10 rounded-xl border border-navy-700 bg-navy-950 px-3 text-xs font-medium text-white"
              >
                <option value="desc">Newest First</option>
                <option value="asc">Oldest First</option>
              </select>

              <label className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-navy-700 bg-navy-900 px-3 text-xs text-slate-200">
                <input
                  type="checkbox"
                  checked={includeUnknownDates}
                  onChange={(e) => setIncludeUnknownDates(e.target.checked)}
                  className="h-4 w-4 accent-violet-500"
                />
                Include unknown dates
              </label>
            </div>
          </div>
        </form>
      </section>

      {error && (
        <div
          role="alert"
          className="rounded-2xl border border-rose-400/40 bg-rose-500/15 px-5 py-4 text-sm text-rose-100"
        >
          {error}
        </div>
      )}

      {/* Caregiver Create Memory Form */}
      {isCaregiverOrAdmin && showCreateMemory && (
        <section className="rounded-3xl border border-violet-400/35 bg-navy-850/95 p-6 shadow-xl sm:p-8">
          <h3 className="mb-4 text-xl font-semibold text-white">Add Memory to Timeline</h3>
          <form onSubmit={(e) => void handleCreateMemory(e)} className="grid gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5 sm:col-span-2">
              <span className="text-sm font-medium text-slate-200">Title</span>
              <input
                type="text"
                required
                minLength={2}
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                placeholder="Family trip to Mysore"
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-white"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-slate-200">Category</span>
              <select
                value={newCategory}
                onChange={(e) => setNewCategory(e.target.value)}
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-white"
              >
                {categories.map((cat) => (
                  <option key={cat.id} value={cat.slug}>
                    {cat.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-slate-200">Event Group (optional)</span>
              <input
                type="text"
                value={newEventGroup}
                onChange={(e) => setNewEventGroup(e.target.value)}
                placeholder="Mysore Holiday 2018"
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-white"
              />
            </label>

            <div className="space-y-1.5">
              <span className="text-sm font-medium text-slate-200">Date Precision</span>
              <select
                value={newPrecision}
                onChange={(e) =>
                  setNewPrecision(e.target.value as "exact" | "approximate" | "unknown")
                }
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-white"
              >
                <option value="exact">Exact Date</option>
                <option value="approximate">Approximate Year / Season</option>
                <option value="unknown">Date Unknown</option>
              </select>
            </div>

            {newPrecision === "exact" ? (
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-slate-200">Exact Event Date</span>
                <input
                  type="date"
                  value={newDate}
                  onChange={(e) => setNewDate(e.target.value)}
                  className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-white"
                />
              </label>
            ) : newPrecision === "approximate" ? (
              <div className="grid grid-cols-2 gap-3">
                <label className="block space-y-1.5">
                  <span className="text-sm font-medium text-slate-200">Approx. Year</span>
                  <input
                    type="number"
                    min={1850}
                    max={2100}
                    value={newYear}
                    onChange={(e) => setNewYear(e.target.value)}
                    placeholder="2018"
                    className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-white"
                  />
                </label>
                <label className="block space-y-1.5">
                  <span className="text-sm font-medium text-slate-200">Label</span>
                  <input
                    type="text"
                    value={newApproxLabel}
                    onChange={(e) => setNewApproxLabel(e.target.value)}
                    placeholder="Summer 2018"
                    className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-white"
                  />
                </label>
              </div>
            ) : (
              <div className="flex items-end pb-3 text-xs text-slate-400">
                Placed in the Date Unknown section without guessing a year.
              </div>
            )}

            <div className="space-y-2 sm:col-span-2">
              <span className="block text-sm font-medium text-slate-200">
                Associate Family Members
              </span>
              {familyMembers.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {familyMembers.map((fm) => (
                    <button
                      key={fm.id}
                      type="button"
                      onClick={() => toggleId(selectedMemberIds, fm.id, setSelectedMemberIds)}
                      className={`min-h-9 rounded-full px-3.5 text-xs font-medium transition ${
                        selectedMemberIds.includes(fm.id)
                          ? "bg-violet-500 text-white"
                          : "border border-navy-700 bg-navy-900 text-slate-300"
                      }`}
                    >
                      {fm.full_name} ({fm.relationship_to_patient})
                    </button>
                  ))}
                </div>
              )}
              <div className="flex flex-wrap gap-2 pt-1">
                <input
                  type="text"
                  value={memberName}
                  onChange={(e) => setMemberName(e.target.value)}
                  placeholder="New family member name (e.g. Rahul)"
                  className="min-h-10 rounded-xl border border-navy-700 bg-navy-950 px-3 text-xs text-white"
                />
                <input
                  type="text"
                  value={memberRelation}
                  onChange={(e) => setMemberRelation(e.target.value)}
                  placeholder="Relationship (e.g. Son)"
                  className="min-h-10 rounded-xl border border-navy-700 bg-navy-950 px-3 text-xs text-white"
                />
                <button
                  type="button"
                  onClick={() => void handleAddFamilyMember()}
                  className="min-h-10 rounded-xl border border-violet-400/40 bg-violet-500/15 px-3 text-xs font-semibold text-violet-100"
                >
                  + Add Person
                </button>
              </div>
            </div>

            <label className="block space-y-1.5 sm:col-span-2">
              <span className="text-sm font-medium text-slate-200">
                Additional People Names (comma-separated)
              </span>
              <input
                type="text"
                value={newPeopleNames}
                onChange={(e) => setNewPeopleNames(e.target.value)}
                placeholder="Rahul, Meera"
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-white"
              />
            </label>

            <label className="block space-y-1.5 sm:col-span-2">
              <span className="text-sm font-medium text-slate-200">Memory Description</span>
              <textarea
                required
                minLength={3}
                rows={3}
                value={newDesc}
                onChange={(e) => setNewDesc(e.target.value)}
                placeholder="Enter accurate facts and warm context."
                className="w-full rounded-xl border border-navy-700 bg-navy-950 p-4 text-white"
              />
            </label>

            <div className="sm:col-span-2">
              <button
                type="submit"
                disabled={savingMemory}
                className="min-h-12 rounded-xl bg-violet-500 px-6 text-sm font-semibold text-white hover:bg-violet-400 disabled:opacity-60"
              >
                {savingMemory ? "Saving..." : "Save to Timeline"}
              </button>
            </div>
          </form>
        </section>
      )}

      {/* Caregiver Photograph Upload & Linking Studio */}
      {isCaregiverOrAdmin && showPhotoStudio && (
        <section className="space-y-6 rounded-3xl border border-violet-400/35 bg-navy-850/95 p-6 shadow-xl sm:p-8">
          <div>
            <h3 className="text-xl font-semibold text-white">Photograph Upload & Memory Linking</h3>
            <p className="text-xs text-slate-300">
              {faceRecognitionDemoMode
                ? "Upload a photo or tag one already in this patient's library. In local demo mode, a tagged clear single-face photo can be enrolled directly."
                : "Upload a photo or tag one already in this patient's library. For face recognition, create the person in People, get consent, tag a clear single-face photo, then enroll it."}
            </p>
          </div>

          <form onSubmit={(e) => void handlePhotoUpload(e)} className="grid gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-slate-200">Photograph File (JPEG/PNG/WebP)</span>
              <input
                ref={photoInputRef}
                type="file"
                required
                accept="image/jpeg,image/png,image/webp"
                onChange={(e: ChangeEvent<HTMLInputElement>) => {
                  setPhotoFile(e.target.files?.[0] ?? null);
                  setPhotoUploadSuccess(null);
                  setError(null);
                }}
                aria-describedby="photo-file-help"
                className="block min-h-12 w-full cursor-pointer rounded-xl border border-navy-700 bg-white p-2.5 text-sm text-slate-700 file:mr-3 file:cursor-pointer file:rounded-lg file:border-0 file:bg-sky-100 file:px-3 file:py-2 file:font-semibold file:text-sky-800 hover:file:bg-sky-200"
              />
              <span id="photo-file-help" className="block text-xs text-slate-500">
                {photoFile
                  ? `Selected: ${photoFile.name}`
                  : "No photo selected yet. Choose a JPEG, PNG, or WebP image to enable upload."}
              </span>
            </label>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-slate-200">Link to Existing Memory</span>
              <select
                value={photoTargetMemoryId}
                onChange={(e) => setPhotoTargetMemoryId(e.target.value)}
                className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-sm text-white"
              >
                <option value="">Keep unlinked for now</option>
                {allTimelineMemories.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.title} ({formatMemoryDate(m)})
                  </option>
                ))}
              </select>
            </label>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-slate-200">Caption</span>
              <input
                type="text"
                value={photoCaption}
                onChange={(e) => setPhotoCaption(e.target.value)}
                placeholder="At Mysore Palace courtyard"
                className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-sm text-white"
              />
            </label>

            <div className="grid grid-cols-2 gap-3">
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-slate-200">Photo Date</span>
                <input
                  type="date"
                  value={photoTakenDate}
                  onChange={(e) => setPhotoTakenDate(e.target.value)}
                  className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-sm text-white"
                />
              </label>
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-slate-200">Approx. Label</span>
                <input
                  type="text"
                  value={photoTakenLabel}
                  onChange={(e) => setPhotoTakenLabel(e.target.value)}
                  placeholder="Oct 2018"
                  className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-sm text-white"
                />
              </label>
            </div>

            <label className="block space-y-1.5 sm:col-span-2">
              <span className="text-sm font-medium text-slate-200">Description</span>
              <input
                type="text"
                value={photoDescription}
                onChange={(e) => setPhotoDescription(e.target.value)}
                placeholder="Rahul and Appa standing near the garden fountain"
                className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-sm text-white"
              />
            </label>

            {familyMembers.length > 0 && (
              <div className="flex flex-wrap gap-2 sm:col-span-2">
                {familyMembers.map((fm) => (
                  <button
                    key={fm.id}
                    type="button"
                    onClick={() => toggleId(photoMemberIds, fm.id, setPhotoMemberIds)}
                    className={`min-h-9 rounded-full px-3 text-xs font-medium ${
                      photoMemberIds.includes(fm.id)
                        ? "bg-violet-500 text-white"
                        : "border border-navy-700 bg-navy-900 text-slate-300"
                    }`}
                  >
                    Tag {fm.full_name}
                  </button>
                ))}
              </div>
            )}

            <div className="sm:col-span-2">
              <button
                type="submit"
                disabled={!photoFile || uploadingPhoto}
                className="min-h-11 rounded-xl bg-violet-600 px-5 text-sm font-semibold text-white transition hover:bg-violet-700 disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-500"
              >
                {uploadingPhoto ? "Uploading..." : "Upload Photograph"}
              </button>
              {!photoFile && (
                <p className="mt-2 text-sm text-slate-500" role="status">
                  Step 1: choose a photo above. Step 2: this button will become available.
                </p>
              )}
            </div>
          </form>

          {photoUploadSuccess && (
            <p
              role="status"
              className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-800"
            >
              {photoUploadSuccess}
            </p>
          )}

          {photographs.length > 0 && (
            <div className="grid gap-4 border-t border-navy-700/70 pt-5 sm:grid-cols-2 lg:grid-cols-3">
              {photographs.map((photo) => (
                <div
                  key={photo.id}
                  className="space-y-3 rounded-2xl border border-navy-700 bg-navy-900/90 p-4"
                >
                  <AuthorizedImage
                    patientId={photo.patient_id}
                    memoryId={photo.memory_id}
                    imageId={photo.id}
                    alt={photo.caption || photo.original_filename}
                  />
                  <p className="text-sm font-semibold text-white">
                    {photo.caption || photo.original_filename}
                  </p>
                  {photo.description && (
                    <p className="text-xs text-slate-300">{photo.description}</p>
                  )}
                  {isCaregiverOrAdmin && familyMembers.length > 0 && (
                    <div className="space-y-2 rounded-xl border border-sky-100 bg-sky-50 p-3">
                      <p className="text-xs text-slate-700">Tag people in this photo:</p>
                      <div className="flex flex-wrap gap-2">
                        {familyMembers.map((person) => {
                          const isTagged = photo.tagged_family_members.some(
                            (taggedPerson) => taggedPerson.id === person.id,
                          );
                          return (
                            <button
                              key={person.id}
                              type="button"
                              disabled={taggingPhotographId === photo.id}
                              onClick={() =>
                                void handleTogglePhotographTag(photo, person.id)
                              }
                              className={`min-h-9 rounded-lg px-3 text-xs font-semibold ${
                                isTagged
                                  ? "bg-sky-700 text-white"
                                  : "border border-sky-300 bg-white text-sky-900"
                              } disabled:opacity-60`}
                            >
                              {isTagged ? "Tagged: " : "Tag "}
                              {person.full_name}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}
                  {isCaregiverOrAdmin && familyMembers.length === 0 && (
                    <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                      Add the person and relationship in People before tagging this photo for recognition.
                    </p>
                  )}
                  {isCaregiverOrAdmin && photo.tagged_family_members.length > 0 && (
                    <div className="space-y-2 rounded-xl border border-sky-100 bg-sky-50 p-3">
                      <p className="text-xs text-slate-700">
                        For face recognition, choose a tagged person below. Use a clear photo of
                        one face; group photos are not enrolled.
                      </p>
                      {photo.tagged_family_members.map((person) => {
                        const enrollmentKey = `${photo.id}:${person.id}`;
                        return (
                          <div key={person.id} className="space-y-1">
                            <button
                              type="button"
                              disabled={enrollingPhotographKey !== null}
                              onClick={() =>
                                void handleEnrollPhotograph(photo.id, person.id)
                              }
                              className="min-h-9 rounded-lg bg-sky-700 px-3 text-xs font-semibold text-white hover:bg-sky-800 disabled:cursor-not-allowed disabled:opacity-60"
                            >
                              {enrollingPhotographKey === enrollmentKey
                                ? "Checking photo..."
                                : `Use for ${person.full_name}'s face recognition`}
                            </button>
                            {photographEnrollmentResults[enrollmentKey] && (
                              <p role="status" className="text-xs font-medium text-emerald-800">
                                {photographEnrollmentResults[enrollmentKey]}
                              </p>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                  <div className="flex items-center gap-2">
                    <select
                      value={linkTargets[photo.id] ?? photo.memory_id ?? ""}
                      onChange={(e) =>
                        setLinkTargets((prev) => ({ ...prev, [photo.id]: e.target.value }))
                      }
                      aria-label="Select memory to link"
                      className="min-h-9 flex-1 rounded-lg border border-navy-700 bg-navy-950 px-2 text-xs text-white"
                    >
                      <option value="">Select memory...</option>
                      {allTimelineMemories.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.title}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      onClick={() => void handleLinkPhoto(photo.id)}
                      className="inline-flex min-h-9 items-center gap-1 rounded-lg bg-violet-500/20 px-3 text-xs font-semibold text-violet-100 hover:bg-violet-500/35"
                    >
                      <Link2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Link
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Chronological Timeline Groups */}
      {loading ? (
        <div className="rounded-3xl border border-navy-700 bg-navy-850/80 p-10 text-center text-slate-300">
          Loading Memory Lane...
        </div>
      ) : !timeline || timeline.groups.length === 0 ? (
        <div className="rounded-3xl border border-navy-700 bg-navy-850/80 p-10 text-center text-slate-300">
          No memories match the selected timeline filters yet.
        </div>
      ) : (
        <div className="space-y-10">
          {timeline.groups.map((group) => (
            <section key={group.group_key} className="space-y-4">
              <div className="flex items-center gap-3">
                <div className="flex h-10 items-center rounded-xl border border-violet-400/40 bg-violet-500/20 px-4 text-base font-bold text-violet-100">
                  {group.label}
                </div>
                <div className="h-px flex-1 bg-navy-700/80" />
                <span className="text-xs text-slate-400">
                  {group.memories.length}{" "}
                  {group.memories.length === 1 ? "memory" : "memories"}
                </span>
              </div>

              <div className="grid gap-5 md:grid-cols-2">
                {group.memories.map((memory) => (
                  <article
                    key={memory.id}
                    className="flex flex-col justify-between gap-4 rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 shadow-lg transition hover:border-violet-400/50"
                  >
                    <div className="space-y-3">
                      {memory.images.length > 0 && (
                        <AuthorizedImage
                          patientId={memory.patient_id}
                          memoryId={memory.id}
                          imageId={memory.images[0].id}
                          alt={memory.images[0].caption || memory.title}
                          className="h-52 w-full rounded-2xl object-cover"
                        />
                      )}

                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="rounded-lg border border-violet-400/30 bg-violet-500/15 px-3 py-1 text-xs font-semibold text-violet-200">
                          {memory.category.name}
                        </span>
                        <span className="rounded-full bg-emerald-500/20 px-3 py-1 text-xs font-semibold text-emerald-200">
                          {memory.workflow_stage === "approved"
                            ? "Shared with patient"
                            : memory.workflow_stage === "draft"
                              ? "Draft"
                              : "Not shared"}
                        </span>
                      </div>

                      <h3 className="text-xl font-semibold text-white">{memory.title}</h3>
                      <p className="line-clamp-3 text-sm leading-relaxed text-slate-200">
                        {memory.description}
                      </p>

                      <div className="flex flex-wrap gap-3 text-xs text-slate-300">
                        <span className="inline-flex items-center gap-1.5">
                          <Calendar className="h-3.5 w-3.5 text-violet-300" aria-hidden="true" />
                          {formatMemoryDate(memory)}
                        </span>
                        {(memory.related_family_members.length > 0 ||
                          memory.related_people_names.length > 0) && (
                          <span className="inline-flex items-center gap-1.5">
                            <Users className="h-3.5 w-3.5 text-violet-300" aria-hidden="true" />
                            {[
                              ...memory.related_family_members.map(
                                (m) => `${m.full_name} (${m.relationship_to_patient})`,
                              ),
                              ...memory.related_people_names.filter(
                                (n) =>
                                  !memory.related_family_members.some(
                                    (fm) => fm.full_name.toLowerCase() === n.toLowerCase(),
                                  ),
                              ),
                            ].join(", ")}
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-3 border-t border-navy-700/70 pt-4">
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedMemory(memory);
                          setNarration(null);
                        }}
                        className="inline-flex min-h-11 flex-1 items-center justify-center gap-2 rounded-xl bg-violet-500/20 px-4 text-sm font-semibold text-violet-100 transition hover:bg-violet-500/35"
                      >
                        <BookOpen className="h-4 w-4" aria-hidden="true" />
                        View & Narrate
                      </button>

                    </div>
                  </article>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}

      {/* Memory Detail & Grounded AI Narration Modal */}
      {selectedMemory && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={selectedMemory.title}
          className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/80 p-4 backdrop-blur-sm"
        >
          <div className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-3xl border border-navy-700 bg-navy-900 p-6 shadow-2xl sm:p-8">
            <div className="flex items-start justify-between gap-4 border-b border-navy-700/70 pb-4">
              <div>
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="rounded-lg bg-violet-500/20 px-3 py-1 font-semibold text-violet-200">
                    {selectedMemory.category.name}
                  </span>
                  <span className="inline-flex items-center gap-1 text-slate-300">
                    <Clock className="h-3.5 w-3.5 text-violet-300" aria-hidden="true" />
                    {formatMemoryDate(selectedMemory)}
                  </span>
                </div>
                <h3 className="mt-2 text-2xl font-bold text-white">{selectedMemory.title}</h3>
              </div>
              <button
                type="button"
                onClick={() => setSelectedMemory(null)}
                aria-label="Close detail view"
                className="flex h-11 w-11 items-center justify-center rounded-xl border border-navy-700 bg-navy-850 text-slate-200 hover:text-white"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>

            <div className="mt-5 space-y-6">
              <p className="text-base leading-relaxed text-slate-100">
                {selectedMemory.description}
              </p>

              {/* Narration Controls */}
              <div className="rounded-2xl border border-violet-400/35 bg-navy-850 p-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <Sparkles className="h-5 w-5 text-violet-300" aria-hidden="true" />
                    <h4 className="text-base font-semibold text-white">
                      Gentle Memory Narration
                    </h4>
                  </div>

                  <button
                    type="button"
                    disabled={narrating || selectedMemory.workflow_stage !== "approved"}
                    onClick={() => void handleNarrate(selectedMemory)}
                    className="min-h-11 rounded-xl bg-violet-500 px-5 text-sm font-semibold text-white transition hover:bg-violet-400 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {narrating ? "Composing..." : "Narrate This Memory"}
                  </button>
                </div>

                {selectedMemory.workflow_stage !== "approved" && (
                  <p className="mt-2 text-xs text-amber-200">
                    Share this memory with the patient before narrating it.
                  </p>
                )}

                {narration && (
                  <div className="mt-4 space-y-3 border-t border-navy-700/70 pt-4">
                    <p className="text-lg leading-relaxed text-violet-50">{narration.narration}</p>

                    <div className="flex flex-wrap items-center gap-3">
                      <button
                        type="button"
                        onClick={() => handleSpeakNarration(narration.narration)}
                        className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-violet-400/40 bg-violet-500/15 px-4 text-xs font-semibold text-violet-100 hover:bg-violet-500/25"
                      >
                        <Volume2 className="h-4 w-4" aria-hidden="true" />
                        Listen Aloud
                      </button>
                      <span className="text-xs text-slate-400">
                        Source: {narration.source_memory_ids[0].slice(0, 8)}… · Model:{" "}
                        {narration.model_name}
                      </span>
                    </div>

                    <div className="flex flex-wrap gap-2 pt-1">
                      {narration.supplied_facts.map((fact, idx) => (
                        <span
                          key={`${fact.label}-${idx}`}
                          className="rounded-lg border border-navy-700 bg-navy-900 px-2.5 py-1 text-xs text-slate-300"
                        >
                          <strong className="text-violet-200">{fact.label}:</strong> {fact.value}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* Linked Photographs */}
              {selectedMemory.images.length > 0 && (
                <div className="space-y-3">
                  <h4 className="text-sm font-semibold tracking-wide text-slate-300 uppercase">
                    Photographs
                  </h4>
                  <div className="grid gap-4 sm:grid-cols-2">
                    {selectedMemory.images.map((img) => (
                      <figure
                        key={img.id}
                        className="space-y-2 rounded-2xl border border-navy-700 bg-navy-850 p-3"
                      >
                        <AuthorizedImage
                          patientId={selectedMemory.patient_id}
                          memoryId={selectedMemory.id}
                          imageId={img.id}
                          alt={img.caption || img.original_filename}
                          className="h-48 w-full rounded-xl object-cover"
                        />
                        {img.caption && (
                          <figcaption className="text-sm font-medium text-white">
                            {img.caption}
                          </figcaption>
                        )}
                        {img.description && (
                          <p className="text-xs text-slate-300">{img.description}</p>
                        )}
                      </figure>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
