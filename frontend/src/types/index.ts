/**
 * Sentinel Voice - Frontend TypeScript Type Definitions.
 * 
 * Accurately mirrors FastAPI Pydantic request models, response envelopes,
 * and database entities.
 */

// -----------------------------------------------------------------------------
// Unified API Response Envelope
// -----------------------------------------------------------------------------
export interface ApiResponse<T = any> {
  success: boolean;
  message: string;
  data?: T;
  error_code?: string;
}

export interface ApiError {
  detail?: string | { loc: string[]; msg: string; type: string }[];
  message?: string;
  error_code?: string;
  retry_after?: number;
}

// -----------------------------------------------------------------------------
// Authentication & User Models
// -----------------------------------------------------------------------------
export type UserRole = "USER" | "ADMIN" | "SUPER_ADMIN" | "AUDITOR";

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_verified: boolean;
  roles: UserRole[];
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  csrf_token?: string;
  user: User;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface RegisterPayload {
  full_name: string;
  email: string;
  password: string;
  password_confirm: string;
  accept_privacy_terms: boolean;
}

export interface UpdateProfilePayload {
  full_name: string;
}

export interface ChangePasswordPayload {
  current_password: string;
  new_password: string;
  new_password_confirm: string;
}

// -----------------------------------------------------------------------------
// Biometric Consent Models
// -----------------------------------------------------------------------------
export interface ConsentRecord {
  id: string;
  user_id: string;
  consent_type: string;
  consent_version: string;
  granted: boolean;
  created_at: string;
  revoked_at?: string | null;
  valid_until?: string | null;
}

export interface GrantConsentPayload {
  consent_version?: string;
  consent_type?: string;
}

export interface ConsentStatusResponse {
  has_active_consent: boolean;
  record?: ConsentRecord;
}

// -----------------------------------------------------------------------------
// Biometric Voice Models
// -----------------------------------------------------------------------------
export interface EnrollmentSampleMetadata {
  duration_sec: number;
  rms_energy: number;
  peak_amplitude: number;
  audio_format: string;
  snr_db?: number | null;
}

export interface EnrollmentResponse {
  profile_id: string;
  user_id: string;
  status: "ACTIVE" | "REVOKED";
  sample_count: number;
  mean_pairwise_similarity: number;
  model_identifier: string;
  created_at: string;
  samples: EnrollmentSampleMetadata[];
}

export interface VerificationResponse {
  verification_id: string;
  decision: "MATCH" | "NO_MATCH";
  is_match: boolean;
  similarity_score: number;
  applied_threshold: number;
  processing_time_ms: number;
  model_identifier: string;
  threshold_version?: string | null;
  threshold_id?: string | null;
  timestamp: string;
}

export interface VoiceProfile {
  id: string;
  user_id: string;
  status: "ACTIVE" | "REVOKED";
  sample_count: number;
  mean_pairwise_similarity: number;
  model_identifier: string;
  created_at: string;
  updated_at: string;
  revoked_at?: string | null;
}

export interface VoiceProfileDetailResponse extends VoiceProfile {
  enrollment_records: EnrollmentSampleMetadata[];
}

export interface ReEnrollmentResponse {
  profile_id: string;
  previous_profile_id?: string | null;
  status: "ACTIVE" | "REVOKED";
  sample_count: number;
  mean_pairwise_similarity: number;
  message: string;
}

export interface VerificationHistoryItem {
  id: string;
  decision: "MATCH" | "NO_MATCH" | "ERROR";
  is_match: boolean;
  similarity_score: number | null;
  applied_threshold: number | null;
  processing_time_ms: number;
  created_at: string;
  threshold_id?: string | null;
  client_ip?: string | null;
  verification_mode?: "speaker_only" | "combined";
  final_decision?: "ACCEPT" | "REJECT" | null;
  antispoof_decision?: string | null;
  rejection_reason?: string | null;
}

export interface VerificationHistoryResponse {
  total: number;
  skip: number;
  limit: number;
  items: VerificationHistoryItem[];
}

export interface RevocationResponse {
  profile_id: string;
  status: string;
  message: string;
}

// -----------------------------------------------------------------------------
// Operational Health & Monitoring
// -----------------------------------------------------------------------------
export interface HealthLiveResponse {
  status: string;
  service: string;
  version: string;
  timestamp: string;
}

export interface HealthReadyResponse {
  status: "ready" | "unready";
  service: string;
  version: string;
  components: {
    database: {
      status: "connected" | "disconnected";
      latency_ms?: number;
      error?: string;
    };
    redis: {
      status: "connected" | "disabled" | "unavailable";
      mode?: string;
      error?: string;
    };
  };
  timestamp: string;
}

export interface HealthDetailedResponse {
  status: string;
  service: string;
  version: string;
  uptime_seconds: number;
  components: {
    database: {
      status: string;
      latency_ms: number;
    };
    redis: {
      status: string;
    };
  };
  ecapa_engine: {
    model_identifier: string;
    device: string;
    loaded: boolean;
    is_loaded?: boolean;
    embedding_dim: number;
  };
  biometric_storage: {
    storage_root: string;
    accessible: boolean;
  };
  encryption_service: {
    algorithm: string;
    configured: boolean;
  };
  timestamp: string;
}

// -----------------------------------------------------------------------------
// Administrator Fleet & Governance Models
// -----------------------------------------------------------------------------
export interface AdminUserListItem extends User {
  has_voice_profile?: boolean;
}

export interface AdminOverviewResponse {
  users: {
    total: number;
    active: number;
    inactive: number;
  };
  voice_profiles: {
    total: number;
    active: number;
    revoked: number;
  };
  verifications: {
    total: number;
    matches: number;
    no_matches: number;
    match_rate: number;
    avg_latency_ms: number;
  };
  system_health: {
    status: string;
    uptime_seconds: number;
    database_status: string;
    redis_status: string;
    model_loaded: boolean;
    encryption_configured: boolean;
  };
  recent_audit_events: Array<{
    id: string;
    action: string;
    resource_type: string;
    resource_id: string;
    actor_user_id?: string | null;
    created_at: string;
  }>;
}

export interface AdminProfileListItem {
  id: string;
  user_id: string;
  user_email?: string | null;
  user_full_name?: string | null;
  status: "ACTIVE" | "REVOKED";
  sample_count: number;
  mean_pairwise_similarity: number;
  model_identifier: string;
  created_at: string;
  updated_at: string;
  revoked_at?: string | null;
}

export interface AdminProfileListResponse {
  total: number;
  items: AdminProfileListItem[];
}

export interface AdminTimelineItem {
  date: string;
  matches: number;
  no_matches: number;
  total: number;
  avg_latency_ms: number;
}

export interface AdminAnalyticsResponse {
  total_verifications: number;
  matches: number;
  no_matches: number;
  match_rate: number;
  no_match_rate: number;
  average_latency_ms: number;
  timeline: AdminTimelineItem[];
  active_threshold?: {
    version_tag: string;
    model_identifier: string;
    threshold_value: number;
    calibration_dataset: string;
    calibration_criterion: string;
  } | null;
}

export interface ThresholdConfigResponse {
  id: string;
  version_tag: string;
  model_identifier: string;
  threshold_value: number;
  calibration_dataset: string;
  calibration_criterion: string;
  calibration_metadata: Record<string, any>;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface ThresholdCreatePayload {
  version_tag: string;
  model_identifier?: string;
  threshold_value: number;
  calibration_dataset: string;
  calibration_criterion?: string;
  calibration_metadata?: Record<string, any>;
  is_active?: boolean;
}

export interface AdminAuditLogItem {
  id: string;
  actor_user_id?: string | null;
  actor_email?: string | null;
  action: string;
  resource_type: string;
  resource_id: string;
  changes?: Record<string, any> | null;
  created_at: string;
}

export interface AdminAuditLogListResponse {
  total: number;
  skip: number;
  limit: number;
  items: AdminAuditLogItem[];
}

export interface AdminSecurityEventsResponse {
  total: number;
  events: AdminAuditLogItem[];
  rate_limiter: {
    backend: string;
    rules: Record<string, string>;
    redis_configured: boolean;
  };
}

export interface ThresholdConfig {
  id: string;
  version_tag: string;
  model_identifier: string;
  calibrated_threshold: number;
  eer_percent: number;
  description: string;
  is_active: boolean;
  created_at: string;
}

export interface AuditLogEntry {
  id: string;
  user_id?: string | null;
  action: string;
  ip_address?: string | null;
  user_agent?: string | null;
  status: "SUCCESS" | "FAILURE" | "DENIED";
  details?: Record<string, any>;
  created_at: string;
}

// -----------------------------------------------------------------------------
// Anti-Spoofing Analysis (Preliminary LFCC + LCNN)
// -----------------------------------------------------------------------------
export interface AntiSpoofCheckResponse {
  prediction: "bonafide" | "spoof";
  predicted_class: 0 | 1;
  is_spoof: boolean;
  bonafide_score: number;
  spoof_score: number;
  processing_time_ms: number;
  audio_duration_sec: number;
  input_shape: number[];
  model_identifier: string;
  trained_scope: string;
  replay_detection_supported: boolean;
  scope_notice: string;
}

export interface AntiSpoofHealthResponse {
  status: string;
  model_identifier: string;
  checkpoint_exists: boolean;
  normalization_exists: boolean;
  is_loaded: boolean;
  device: string;
  trained_scope: string;
  replay_detection_supported: boolean;
}

// -----------------------------------------------------------------------------
// Combined Authentication (ECAPA-TDNN + LFCC + LCNN, Phase 2B Experimental)
// -----------------------------------------------------------------------------
export interface CombinedVerificationResponse {
  verification_id: string;
  final_decision: "ACCEPT" | "REJECT";
  authenticated: boolean;
  reason:
    | "ALL_CHECKS_PASSED"
    | "SPEAKER_MISMATCH"
    | "SPOOF_DETECTED"
    | "BOTH_CHECKS_FAILED"
    | "SERVICE_UNAVAILABLE";
  speaker_decision: "MATCH" | "NO_MATCH" | "UNAVAILABLE" | "TIMEOUT" | "ERROR";
  speaker_is_match: boolean | null;
  speaker_similarity_score: number | null;
  speaker_applied_threshold: number | null;
  speaker_threshold_version?: string | null;
  speaker_status: "COMPLETED" | "UNAVAILABLE" | "TIMEOUT" | "ERROR";
  antispoof_decision: "BONAFIDE" | "SPOOF" | "UNAVAILABLE" | "TIMEOUT" | "ERROR";
  bonafide_score: number | null;
  spoof_score: number | null;
  antispoof_status: "COMPLETED" | "UNAVAILABLE" | "TIMEOUT" | "ERROR";
  processing_time_ms: number;
  audio_duration_sec?: number | null;
  model_identifiers: Record<string, string>;
  experimental: boolean;
  trained_scope: string;
  replay_detection_supported: boolean;
  scope_notice: string;
  audit_recorded: boolean;
  timestamp: string;
}

