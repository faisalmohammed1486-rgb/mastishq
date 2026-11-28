export interface HealthStatus {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  phase: string;
  face_recognition_demo_mode: boolean;
  timestamp: string;
}

export type ExperienceMode = "patient" | "caregiver";

export interface PlannedModule {
  id: string;
  title: string;
  summary: string;
  audience: "patient" | "caregiver" | "shared";
  targetPhase: string;
}

export type UserRole = "patient" | "caregiver" | "administrator";

export interface CaregiverProfile {
  id: string;
  phone_number: string | null;
  relationship_title: string | null;
  organization: string | null;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  auth_provider?: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  caregiver_profile: CaregiverProfile | null;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface AuthResponse {
  tokens: TokenPair;
  user: User;
}

export interface GoogleProfilePreview {
  email: string;
  full_name: string;
  picture?: string | null;
}

export interface GoogleAuthResponse {
  status: "authenticated" | "role_required";
  tokens?: TokenPair | null;
  user?: User | null;
  setup_token?: string | null;
  google_profile?: GoogleProfilePreview | null;
}

export interface Patient {
  id: string;
  user_id: string | null;
  created_by_user_id: string;
  display_name: string;
  preferred_name: string | null;
  date_of_birth: string | null;
  language_preference: string;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export type PatientAccessRequestStatus = "pending" | "approved" | "rejected";

export interface PatientAccessRequest {
  id: string;
  patient_id: string;
  patient_name: string;
  requester_user_id: string;
  requester_name: string;
  requester_email: string;
  relationship_label: string;
  status: PatientAccessRequestStatus;
  reviewed_by_user_id: string | null;
  reviewed_at: string | null;
  review_note: string | null;
  created_at: string;
}

export interface PatientSharingInfo {
  patient_id: string;
  patient_name: string;
  share_code: string;
  access_requests: PatientAccessRequest[];
}

export type PermissionLevel = "primary" | "contributor" | "viewer";
export type RelationshipStatus = "pending" | "active" | "revoked";

export interface CaregiverRelationship {
  id: string;
  caregiver_id: string;
  caregiver_user_id: string;
  caregiver_name: string;
  caregiver_email: string;
  patient_id: string;
  relationship_label: string;
  permission_level: PermissionLevel;
  can_manage_memories: boolean;
  can_manage_consents: boolean;
  status: RelationshipStatus;
  created_at: string;
  updated_at: string;
}

export type ConsentStatus = "granted" | "revoked" | "pending";

export interface ConsentRecord {
  id: string;
  patient_id: string;
  scope: string;
  status: ConsentStatus;
  granted_by_user_id: string;
  granted_at: string | null;
  revoked_at: string | null;
  notes: string | null;
  updated_at: string;
}

export interface AuditLogEntry {
  id: string;
  patient_id: string | null;
  actor_user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  status: string;
  details: Record<string, unknown>;
  request_id: string | null;
  created_at: string;
}

export interface MemoryCategory {
  id: string;
  slug: string;
  name: string;
  description: string | null;
  is_system: boolean;
}

export interface MemoryImage {
  id: string;
  memory_id: string | null;
  patient_id: string;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  checksum_sha256: string;
  caption: string | null;
  description: string | null;
  taken_date: string | null;
  taken_date_label: string | null;
  tagged_family_members: RelatedPersonSummary[];
  created_at: string;
}

export interface FamilyMember {
  id: string;
  patient_id: string;
  full_name: string;
  relationship_to_patient: string;
  bio: string | null;
  birth_year: number | null;
  created_at: string;
  updated_at: string;
}

export interface RelatedPersonSummary {
  id: string;
  full_name: string;
  relationship_to_patient: string;
}

export interface MemoryRecord {
  id: string;
  patient_id: string;
  contributor_id: string;
  category: MemoryCategory;
  title: string;
  description: string;
  event_date: string | null;
  event_year: number | null;
  date_precision: "exact" | "approximate" | "unknown";
  approximate_date_label: string | null;
  event_group: string | null;
  related_people_names: string[];
  related_family_members: RelatedPersonSummary[];
  workflow_stage: ContributionStage;
  verification_status: "pending" | "verified" | "rejected";
  verified_by_user_id: string | null;
  verified_at: string | null;
  workflow_stage: "draft" | "submitted" | "pending_review" | "approved" | "rejected";
  consent_status: ConsentStatus;
  qdrant_point_id: string | null;
  sync_status: string;
  images: MemoryImage[];
  created_at: string;
  updated_at: string;
}

export interface TimelineGroup {
  group_key: string;
  label: string;
  memories: MemoryRecord[];
}

export interface TimelineResponse {
  patient_id: string;
  group_by: "year" | "event" | "chronological";
  order: "desc" | "asc";
  total_memories: number;
  degraded_semantic: boolean;
  groups: TimelineGroup[];
}

export interface NarrationFact {
  label: string;
  value: string;
}

export interface MemoryNarrationResponse {
  patient_id: string;
  source_memory_ids: string[];
  narration: string;
  model_name: string;
  degraded_fallback: boolean;
  supplied_facts: NarrationFact[];
}

export interface FamilyMemberPhoto {
  id: string;
  family_member_id: string;
  patient_id: string;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  is_approved: boolean;
  quality_score: number | null;
  quality_notes: string | null;
  created_at: string;
}

export interface PersonProfile {
  id: string;
  patient_id: string;
  full_name: string;
  relationship_to_patient: string;
  bio: string | null;
  birth_year: number | null;
  enrollment_consent_status: ConsentStatus;
  enrollment_consent_at: string | null;
  enrolled_at: string | null;
  verification_status: "pending" | "verified" | "rejected";
  verified_at: string | null;
  embedding_count: number;
  enrollment_photos: FamilyMemberPhoto[];
  created_at: string;
  updated_at: string;
}

export interface FaceQualityReport {
  passed: boolean;
  face_count: number;
  quality_score: number;
  brightness: number;
  sharpness: number;
  face_size_px: number;
  issues: string[];
}

export interface RecognitionResponse {
  status: "recognized" | "unknown" | "uncertain" | "poor_quality" | "multiple_faces";
  patient_id: string;
  person: PersonProfile | null;
  confidence: number | null;
  threshold_used: number;
  introduction: string;
  safety_notice: string;
  quality: FaceQualityReport;
  relevant_memories: MemoryRecord[];
  source_memory_ids: string[];
  frame_retained: boolean;
}

export interface BoundingBox {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  norm_x1: number;
  norm_y1: number;
  norm_x2: number;
  norm_y2: number;
}

export interface DetectedObjectItem {
  object_class: string;
  raw_label: string;
  confidence: number;
  bbox: BoundingBox;
  detected_at: string;
  crop_base64: string | null;
  contextual_description: string;
  is_safety_notice: boolean;
  related_memories: MemoryRecord[];
  source_memory_ids: string[];
}

export interface EnvironmentalAwarenessResponse {
  patient_id: string;
  frame_width: number;
  frame_height: number;
  analyzed_at: string;
  model_name: string;
  model_available: boolean;
  degraded: boolean;
  message: string;
  frame_retained: boolean;
  detections: DetectedObjectItem[];
}

export type CompanionReminderType =
  | "routine"
  | "meal"
  | "hydration"
  | "activity"
  | "medication"
  | "appointment"
  | "family_visit";

export type RecurrenceFrequency = "once" | "daily" | "weekdays" | "weekly";

export interface CompanionSchedule {
  id: string;
  frequency: RecurrenceFrequency;
  time_of_day: string;
  days_of_week: number[];
  specific_date: string | null;
  timezone: string;
  next_run_at: string | null;
  last_run_at: string | null;
}

export interface MedicationDetail {
  id: string;
  medication_name: string;
  caregiver_dosage_note: string | null;
  caregiver_instructions: string;
}

export interface AppointmentDetail {
  id: string;
  provider_or_location: string;
  appointment_at: string;
  notes: string | null;
}

export interface FamilyVisitDetail {
  id: string;
  visitor_name: string;
  relationship_label: string | null;
  family_member_id: string | null;
  visit_at: string;
  notes: string | null;
}

export interface CompanionReminder {
  id: string;
  patient_id: string;
  title: string;
  instructions: string | null;
  reminder_type: CompanionReminderType;
  timezone: string;
  is_active: boolean;
  is_paused: boolean;
  grace_period_minutes: number;
  schedules: CompanionSchedule[];
  medication_detail: MedicationDetail | null;
  appointment_detail: AppointmentDetail | null;
  family_visit_detail: FamilyVisitDetail | null;
  created_at: string;
  updated_at: string;
}

export interface CompanionOccurrence {
  id: string;
  reminder_id: string;
  patient_id: string;
  scheduled_for: string;
  status: "due" | "snoozed" | "acknowledged" | "missed";
  snoozed_until: string | null;
  snooze_count: number;
  acknowledged_at: string | null;
  note: string | null;
  reminder_title: string;
  reminder_type: string;
  instructions: string | null;
  medication_detail: MedicationDetail | null;
  acknowledgement_disclaimer: string;
}

export interface CaregiverNotification {
  id: string;
  patient_id: string;
  reminder_id: string;
  notification_type: string;
  title: string;
  message: string;
  delivery_channel: string;
  delivery_status: "pending" | "sent" | "read";
  delivered_at: string | null;
  read_at: string | null;
  created_at: string;
}

export interface CompanionDashboard {
  patient_id: string;
  patient_display_name: string;
  timezone: string;
  current_local_datetime: string;
  current_reminder: CompanionOccurrence | null;
  todays_activities: CompanionReminder[];
  upcoming_appointments: CompanionReminder[];
  upcoming_visits: CompanionReminder[];
  unread_notifications_count: number;
}

export interface MemorySearchHit {
  source_id: string;
  score: number;
  match_reasons: string[];
  memory: MemoryRecord;
}

export interface MemorySearchResponse {
  patient_id: string;
  query: string | null;
  mode: "hybrid" | "semantic" | "keyword";
  total: number;
  degraded_semantic: boolean;
  results: MemorySearchHit[];
}

export interface EvidenceMemorySource {
  memory_id: string;
  title: string;
  description: string;
  category_name: string | null;
  event_date: string | null;
  event_year: number | null;
  approximate_date_label: string | null;
  related_people: string[];
  score: number;
  match_reasons: string[];
  primary_image_id: string | null;
}

export interface SpeechSynthesisPayload {
  mode: "audio_bytes" | "browser_speech_synthesis" | "unavailable";
  provider: string;
  mime_type: string | null;
  audio_base64: string | null;
  message: string | null;
}

export interface ConversationTurn {
  id: string;
  session_id: string;
  patient_id: string;
  user_id: string;
  input_mode: "text" | "voice";
  question_text: string;
  rewritten_query: string | null;
  answer_text: string;
  source_memory_ids: string[];
  sources: EvidenceMemorySource[];
  insufficient_evidence: boolean;
  safety_flagged: boolean;
  safety_reason: string | null;
  hallucination_rejected: boolean;
  degraded_fallback: boolean;
  model_name: string;
  speech: SpeechSynthesisPayload | null;
  created_at: string;
}

export interface ConversationSessionSummary {
  id: string;
  patient_id: string;
  title: string;
  is_archived: boolean;
  turn_count: number;
  last_question: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConversationSessionDetail {
  id: string;
  patient_id: string;
  title: string;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
  turns: ConversationTurn[];
}

export interface ConversationHistoryResponse {
  patient_id: string;
  sessions: ConversationSessionSummary[];
  active_session: ConversationSessionDetail | null;
}

export interface RepeatSpeechResponse {
  turn_id: string;
  patient_id: string;
  text: string;
  speech: SpeechSynthesisPayload;
}

export type InvitationStatus = "pending" | "accepted" | "rejected" | "expired" | "revoked";

export type ContributionStage =
  | "draft"
  | "submitted"
  | "pending_review"
  | "approved"
  | "rejected";

export interface CaregiverInvitation {
  id: string;
  patient_id: string;
  patient_name: string | null;
  invited_by_user_id: string;
  invited_by_name: string | null;
  invitee_email: string;
  invitee_name: string | null;
  relationship_label: string;
  permission_level: PermissionLevel;
  can_manage_memories: boolean;
  can_manage_consents: boolean;
  token: string;
  status: InvitationStatus;
  expires_at: string;
  responded_at: string | null;
  accepted_by_user_id: string | null;
  note: string | null;
  created_at: string;
}

export interface VoiceContribution {
  id: string;
  patient_id: string;
  memory_id: string | null;
  recorded_by_user_id: string;
  recorded_by_name: string | null;
  title: string;
  transcript: string | null;
  original_filename: string | null;
  mime_type: string;
  file_size_bytes: number | null;
  duration_seconds: number | null;
  consent_status: string;
  created_at: string;
}

export interface ContributionItem {
  id: string;
  patient_id: string;
  contributor_id: string;
  contributor_name: string | null;
  contributor_email: string | null;
  category_slug: string;
  category_name: string;
  title: string;
  description: string;
  event_date: string | null;
  event_year: number | null;
  date_precision: string;
  approximate_date_label: string | null;
  event_group: string | null;
  related_people_names: string[];
  workflow_stage: ContributionStage;
  verification_status: string;
  consent_status: string;
  submitted_by_user_id: string | null;
  submitted_at: string | null;
  reviewed_by_user_id: string | null;
  reviewed_by_name: string | null;
  reviewed_at: string | null;
  review_notes: string | null;
  rejection_reason: string | null;
  images: MemoryImage[];
  voice_messages: VoiceContribution[];
  created_at: string;
  updated_at: string;
}

export interface CaregiverDashboard {
  patient_id: string;
  family_members: FamilyMember[];
  caregivers: CaregiverRelationship[];
  invitations: CaregiverInvitation[];
  draft_submissions: ContributionItem[];
  pending_submissions: ContributionItem[];
  approved_submissions: ContributionItem[];
  rejected_submissions: ContributionItem[];
  voice_messages: VoiceContribution[];
  contribution_history: AuditLogEntry[];
}

// Phase 08 — Familiar Voice Messages
export interface FamilyMemberSummary {
  id: string;
  name: string;
  relationship: string | null;
}

export interface VoiceMessage {
  id: string;
  patient_id: string;
  recorded_by_user_id: string;
  recorded_by_name: string | null;
  family_member_id: string | null;
  family_member: FamilyMemberSummary | null;
  memory_id: string | null;
  title: string;
  description: string | null;
  transcript: string | null;
  mime_type: string;
  file_size_bytes: number | null;
  duration_seconds: number | null;
  consent_status: string;
  consent_acknowledged: boolean;
  consent_revoked_at: string | null;
  is_available: boolean;
  scheduled_playback_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface VoiceMessageListResponse {
  items: VoiceMessage[];
  total: number;
}

export interface VoiceMessageUpdate {
  title?: string;
  description?: string;
  memory_id?: string | null;
  family_member_id?: string | null;
  is_available?: boolean;
  scheduled_playback_at?: string | null;
}
