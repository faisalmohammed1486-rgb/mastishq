import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import {
  BookHeart,
  Calendar,
  CheckCircle2,
  ImagePlus,
  Search,
  Sparkles,
  Trash2,
  Users,
  XCircle,
} from "lucide-react";
import { AuthorizedImage } from "../components/AuthorizedImage";
import { useAuth } from "../context/AuthContext";
import {
  createMemory,
  deleteMemory,
  listMemories,
  listMemoryCategories,
  searchMemories,
  updateMemory,
  uploadMemoryImage,
  verifyMemory,
} from "../services/memories";
import type { MemoryCategory, MemoryRecord, MemorySearchHit } from "../types/api";

export function MemoriesPage() {
  const { user, activePatient } = useAuth();
  const [categories, setCategories] = useState<MemoryCategory[]>([]);
  const [memories, setMemories] = useState<MemoryRecord[]>([]);
  const [searchHits, setSearchHits] = useState<MemorySearchHit[] | null>(null);
  const [degradedSemantic, setDegradedSemantic] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Create / Edit memory form
  const [editingId, setEditingId] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [categorySlug, setCategorySlug] = useState("family");
  const [eventDate, setEventDate] = useState("");
  const [peopleText, setPeopleText] = useState("");
  const [saving, setSaving] = useState(false);

  // Search filters
  const [query, setQuery] = useState("");
  const [searchMode, setSearchMode] = useState<"hybrid" | "semantic" | "keyword">("hybrid");
  const [filterCategory, setFilterCategory] = useState("");
  const [filterPerson, setFilterPerson] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const isCaregiverOrAdmin = user?.role === "caregiver" || user?.role === "administrator";

  const loadInitial = useCallback(async () => {
    if (!activePatient) return;
    setLoading(true);
    setError(null);
    try {
      const [cats, mems] = await Promise.all([
        listMemoryCategories(),
        listMemories(activePatient.id),
      ]);
      setCategories(cats);
      setMemories(mems);
      setSearchHits(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load memories.");
    } finally {
      setLoading(false);
    }
  }, [activePatient]);

  useEffect(() => {
    void loadInitial();
  }, [loadInitial]);

  if (!activePatient) {
    return (
      <div className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-8 text-center text-slate-300">
        Select or create a patient profile first to view and manage memories.
      </div>
    );
  }

  const resetForm = () => {
    setEditingId(null);
    setTitle("");
    setDescription("");
    setCategorySlug("family");
    setEventDate("");
    setPeopleText("");
  };

  const handleSaveMemory = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    const people = peopleText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    try {
      if (editingId) {
        await updateMemory(activePatient.id, editingId, {
          title,
          description,
          category_slug: categorySlug,
          event_date: eventDate || null,
          related_people_names: people,
        });
      } else {
        await createMemory(activePatient.id, {
          title,
          description,
          category_slug: categorySlug,
          event_date: eventDate || null,
          related_people_names: people,
        });
      }
      resetForm();
      await loadInitial();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to save memory.");
    } finally {
      setSaving(false);
    }
  };

  const handleSearch = async (event: FormEvent) => {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await searchMemories(activePatient.id, {
        q: query.trim() || undefined,
        mode: searchMode,
        category: filterCategory || undefined,
        person: filterPerson.trim() || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        include_unverified: isCaregiverOrAdmin,
      });
      setSearchHits(res.results);
      setDegradedSemantic(res.degraded_semantic);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleUploadImage = async (memoryId: string, event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setError(null);
    try {
      await uploadMemoryImage(activePatient.id, memoryId, file);
      await loadInitial();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Image upload failed.");
    }
  };

  const handleVerify = async (memoryId: string, status: "verified" | "rejected") => {
    setError(null);
    try {
      await verifyMemory(activePatient.id, memoryId, status);
      await loadInitial();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification update failed.");
    }
  };

  const handleDelete = async (memoryId: string) => {
    setError(null);
    try {
      await deleteMemory(activePatient.id, memoryId);
      await loadInitial();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to delete memory.");
    }
  };

  const startEdit = (mem: MemoryRecord) => {
    setEditingId(mem.id);
    setTitle(mem.title);
    setDescription(mem.description);
    setCategorySlug(mem.category.slug);
    setEventDate(mem.event_date ?? "");
    setPeopleText(mem.related_people_names.join(", "));
  };

  const displayedItems: Array<{ memory: MemoryRecord; hit?: MemorySearchHit }> =
    searchHits !== null
      ? searchHits.map((hit) => ({ memory: hit.memory, hit }))
      : memories.map((memory) => ({ memory }));

  return (
    <div className="space-y-8">
      {error && (
        <div
          role="alert"
          className="rounded-2xl border border-rose-400/40 bg-rose-500/15 px-5 py-4 text-sm text-rose-100"
        >
          {error}
        </div>
      )}

      {/* Unified Memory Retrieval Bar */}
      <section className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 shadow-xl sm:p-8">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Search className="h-6 w-6 text-violet-300" aria-hidden="true" />
            <div>
              <h2 className="text-xl font-bold text-white">
                Memory Retrieval — {activePatient.display_name}
              </h2>
              <p className="text-xs text-slate-300">
                Search by semantic meaning, keyword, person, category, or date range.
              </p>
            </div>
          </div>

          {searchHits !== null && (
            <button
              type="button"
              onClick={() => void loadInitial()}
              className="min-h-10 rounded-xl border border-navy-700 bg-navy-900 px-4 text-xs font-semibold text-violet-200 hover:border-violet-400"
            >
              Clear Search
            </button>
          )}
        </div>

        <form onSubmit={(e) => void handleSearch(e)} className="grid gap-4 md:grid-cols-6">
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search memories (e.g. summer picnic in Shimla)"
            className="min-h-12 rounded-xl border border-navy-700 bg-navy-950 px-4 text-sm text-white placeholder:text-slate-500 focus:border-violet-400 focus:outline-none md:col-span-3"
          />

          <select
            value={searchMode}
            onChange={(e) => setSearchMode(e.target.value as "hybrid" | "semantic" | "keyword")}
            aria-label="Search mode"
            className="min-h-12 rounded-xl border border-navy-700 bg-navy-950 px-3 text-sm text-white focus:border-violet-400 focus:outline-none"
          >
            <option value="hybrid">Hybrid (Semantic + Keyword)</option>
            <option value="semantic">Semantic Only</option>
            <option value="keyword">Keyword Only</option>
          </select>

          <select
            value={filterCategory}
            onChange={(e) => setFilterCategory(e.target.value)}
            aria-label="Category filter"
            className="min-h-12 rounded-xl border border-navy-700 bg-navy-950 px-3 text-sm text-white focus:border-violet-400 focus:outline-none"
          >
            <option value="">All Categories</option>
            {categories.map((cat) => (
              <option key={cat.id} value={cat.slug}>
                {cat.name}
              </option>
            ))}
          </select>

          <input
            type="text"
            value={filterPerson}
            onChange={(e) => setFilterPerson(e.target.value)}
            placeholder="Person name"
            aria-label="Filter by person"
            className="min-h-12 rounded-xl border border-navy-700 bg-navy-950 px-4 text-sm text-white placeholder:text-slate-500 focus:border-violet-400 focus:outline-none"
          />

          <label className="flex flex-col gap-1 text-xs text-slate-300 md:col-span-2">
            <span>From Date</span>
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="min-h-11 rounded-xl border border-navy-700 bg-navy-950 px-3 text-sm text-white focus:border-violet-400 focus:outline-none"
            />
          </label>

          <label className="flex flex-col gap-1 text-xs text-slate-300 md:col-span-2">
            <span>To Date</span>
            <input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="min-h-11 rounded-xl border border-navy-700 bg-navy-950 px-3 text-sm text-white focus:border-violet-400 focus:outline-none"
            />
          </label>

          <div className="flex items-end md:col-span-2">
            <button
              type="submit"
              disabled={loading}
              className="min-h-11 w-full rounded-xl bg-violet-500 px-5 text-sm font-semibold text-white transition hover:bg-violet-400 disabled:opacity-60"
            >
              {loading ? "Searching..." : "Search Memories"}
            </button>
          </div>
        </form>

        {searchHits !== null && degradedSemantic && (
          <p className="mt-3 text-xs text-amber-200">
            Semantic vector search is currently in fallback mode (Qdrant offline or semantic
            consent disabled); results are served from PostgreSQL.
          </p>
        )}
      </section>

      {/* Caregiver Create / Edit Memory Form */}
      {isCaregiverOrAdmin && (
        <section className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 shadow-xl sm:p-8">
          <div className="mb-5 flex items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <BookHeart className="h-6 w-6 text-violet-300" aria-hidden="true" />
              <h3 className="text-xl font-semibold text-white">
                {editingId ? "Edit Memory" : "Add a Personal Memory"}
              </h3>
            </div>
            {editingId && (
              <button
                type="button"
                onClick={resetForm}
                className="text-sm font-medium text-slate-300 hover:text-white"
              >
                Cancel Edit
              </button>
            )}
          </div>

          <form onSubmit={(e) => void handleSaveMemory(e)} className="grid gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5 sm:col-span-2">
              <span className="text-sm font-medium text-slate-200">Memory Title</span>
              <input
                type="text"
                required
                minLength={2}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Sunday morning walk in Lalbagh Garden"
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white focus:border-violet-400 focus:outline-none"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-slate-200">Category</span>
              <select
                value={categorySlug}
                onChange={(e) => setCategorySlug(e.target.value)}
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-base text-white focus:border-violet-400 focus:outline-none"
              >
                {categories.map((cat) => (
                  <option key={cat.id} value={cat.slug}>
                    {cat.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-slate-200">Event Date</span>
              <input
                type="date"
                value={eventDate}
                onChange={(e) => setEventDate(e.target.value)}
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white focus:border-violet-400 focus:outline-none"
              />
            </label>

            <label className="block space-y-1.5 sm:col-span-2">
              <span className="text-sm font-medium text-slate-200">
                Related People <span className="text-slate-400">(comma-separated)</span>
              </span>
              <input
                type="text"
                value={peopleText}
                onChange={(e) => setPeopleText(e.target.value)}
                placeholder="Meera, Ananya, Uncle Mohan"
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white focus:border-violet-400 focus:outline-none"
              />
            </label>

            <label className="block space-y-1.5 sm:col-span-2">
              <span className="text-sm font-medium text-slate-200">Story & Details</span>
              <textarea
                required
                minLength={3}
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Share warm details about who was there, where it happened, and why it matters."
                className="w-full rounded-xl border border-navy-700 bg-navy-950 p-4 text-base text-white focus:border-violet-400 focus:outline-none"
              />
            </label>

            <div className="sm:col-span-2">
              <button
                type="submit"
                disabled={saving}
                className="min-h-12 rounded-xl bg-violet-500 px-6 py-3 text-base font-semibold text-white transition hover:bg-violet-400 disabled:opacity-60"
              >
                {saving ? "Saving..." : editingId ? "Save Memory Changes" : "Save Memory"}
              </button>
            </div>
          </form>
        </section>
      )}

      {/* Memory Cards List */}
      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-xl font-semibold text-white">
            {searchHits !== null
              ? `Search Results (${displayedItems.length})`
              : `Memories (${displayedItems.length})`}
          </h3>
        </div>

        {displayedItems.length === 0 ? (
          <div className="rounded-2xl border border-navy-700 bg-navy-850/70 p-8 text-center text-slate-300">
            No matching memories found for {activePatient.display_name}.
          </div>
        ) : (
          <div className="grid gap-5 md:grid-cols-2">
            {displayedItems.map(({ memory, hit }) => (
              <article
                key={memory.id}
                className="flex flex-col justify-between gap-4 rounded-2xl border border-navy-700/80 bg-navy-850/90 p-6"
              >
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="rounded-lg border border-violet-400/30 bg-violet-500/15 px-3 py-1 text-xs font-semibold text-violet-200">
                      {memory.category.name}
                    </span>
                    <div className="flex items-center gap-2 text-xs">
                      <span
                        className={`rounded-full px-2.5 py-0.5 font-medium capitalize ${
                          memory.verification_status === "verified"
                            ? "bg-emerald-500/20 text-emerald-200"
                            : memory.verification_status === "rejected"
                              ? "bg-rose-500/20 text-rose-200"
                              : "bg-amber-500/20 text-amber-200"
                        }`}
                      >
                        {memory.verification_status}
                      </span>
                      <span className="rounded-full bg-navy-900 px-2.5 py-0.5 text-slate-300">
                        Sync: {memory.sync_status}
                      </span>
                    </div>
                  </div>

                  <h4 className="text-lg font-semibold text-white">{memory.title}</h4>
                  <p className="text-sm leading-relaxed text-slate-200">{memory.description}</p>

                  <div className="flex flex-wrap gap-3 text-xs text-slate-300">
                    {memory.event_date && (
                      <span className="inline-flex items-center gap-1.5">
                        <Calendar className="h-3.5 w-3.5 text-violet-300" aria-hidden="true" />
                        {memory.event_date}
                      </span>
                    )}
                    {memory.related_people_names.length > 0 && (
                      <span className="inline-flex items-center gap-1.5">
                        <Users className="h-3.5 w-3.5 text-violet-300" aria-hidden="true" />
                        {memory.related_people_names.join(", ")}
                      </span>
                    )}
                    {hit && (
                      <span className="inline-flex items-center gap-1.5 text-violet-200">
                        <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                        Score: {hit.score.toFixed(2)} ({hit.match_reasons.join(", ")})
                      </span>
                    )}
                  </div>

                  {memory.images.length > 0 && (
                    <div className="grid grid-cols-2 gap-2 pt-2">
                      {memory.images.map((img) => (
                        <AuthorizedImage
                          key={img.id}
                          patientId={memory.patient_id}
                          memoryId={memory.id}
                          imageId={img.id}
                          alt={img.caption || img.original_filename}
                        />
                      ))}
                    </div>
                  )}
                </div>

                {isCaregiverOrAdmin && (
                  <div className="flex flex-wrap items-center gap-2 border-t border-navy-700/70 pt-4">
                    <label className="inline-flex min-h-10 cursor-pointer items-center gap-1.5 rounded-xl border border-navy-700 bg-navy-900 px-3 text-xs font-medium text-slate-200 hover:border-violet-400">
                      <ImagePlus className="h-4 w-4 text-violet-300" aria-hidden="true" />
                      <span>Add Photo</span>
                      <input
                        type="file"
                        accept="image/jpeg,image/png,image/webp"
                        className="hidden"
                        onChange={(e) => void handleUploadImage(memory.id, e)}
                      />
                    </label>

                    <button
                      type="button"
                      onClick={() => startEdit(memory)}
                      className="min-h-10 rounded-xl border border-navy-700 bg-navy-900 px-3 text-xs font-medium text-slate-200 hover:border-violet-400"
                    >
                      Edit
                    </button>

                    {memory.verification_status !== "verified" && (
                      <button
                        type="button"
                        onClick={() => void handleVerify(memory.id, "verified")}
                        className="inline-flex min-h-10 items-center gap-1 rounded-xl border border-emerald-400/40 bg-emerald-500/15 px-3 text-xs font-medium text-emerald-100 hover:bg-emerald-500/25"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                        Verify
                      </button>
                    )}

                    {memory.verification_status !== "rejected" && (
                      <button
                        type="button"
                        onClick={() => void handleVerify(memory.id, "rejected")}
                        className="inline-flex min-h-10 items-center gap-1 rounded-xl border border-amber-400/40 bg-amber-500/15 px-3 text-xs font-medium text-amber-100 hover:bg-amber-500/25"
                      >
                        <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                        Reject
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={() => void handleDelete(memory.id)}
                      className="ml-auto inline-flex min-h-10 items-center gap-1 rounded-xl border border-rose-400/30 bg-rose-500/10 px-3 text-xs font-medium text-rose-200 hover:bg-rose-500/20"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Delete
                    </button>
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
