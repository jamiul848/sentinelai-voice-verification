import { apiClient } from "../client";
import { validateAntiSpoofAudioFile } from "@/services/antispoof.service";
import {
  CombinedVerificationResponse,
  EnrollmentResponse,
  ReEnrollmentResponse,
  RevocationResponse,
  VerificationHistoryResponse,
  VerificationResponse,
  VoiceProfile,
  VoiceProfileDetailResponse,
} from "@/types";

export class CombinedVerificationServiceError extends Error {
  status?: number;

  constructor(message: string, status?: number) {
    super(message);
    this.name = "CombinedVerificationServiceError";
    this.status = status;
  }
}

function isValidCombinedResponse(
  payload: unknown
): payload is CombinedVerificationResponse {
  if (!payload || typeof payload !== "object") return false;
  const p = payload as Record<string, unknown>;
  return (
    typeof p.verification_id === "string" &&
    (p.final_decision === "ACCEPT" || p.final_decision === "REJECT") &&
    typeof p.authenticated === "boolean" &&
    typeof p.reason === "string" &&
    typeof p.speaker_decision === "string" &&
    typeof p.speaker_status === "string" &&
    typeof p.antispoof_decision === "string" &&
    typeof p.antispoof_status === "string" &&
    typeof p.processing_time_ms === "number"
  );
}

function mapCombinedHttpError(err: any): CombinedVerificationServiceError {
  const status: number | undefined = err?.status ?? err?.response?.status;

  if (status === 401) {
    return new CombinedVerificationServiceError(
      "Your session has expired. Please log in again to perform combined voice authentication.",
      401
    );
  }
  if (status === 403) {
    return new CombinedVerificationServiceError(
      "Biometric consent is required before combined voice verification. Please grant consent first.",
      403
    );
  }
  if (status === 404) {
    return new CombinedVerificationServiceError(
      "No active enrolled voice profile was found. Please complete voice enrollment first.",
      404
    );
  }
  if (status === 400) {
    return new CombinedVerificationServiceError(
      "The submitted audio file is invalid or unsupported. Please record or upload a valid WAV or FLAC sample.",
      400
    );
  }
  if (status === 413) {
    return new CombinedVerificationServiceError(
      "The uploaded audio file exceeds the maximum allowed size (10 MB).",
      413
    );
  }
  if (status === 504) {
    return new CombinedVerificationServiceError(
      "Combined verification timed out before both checks completed. Please retry with a shorter sample.",
      504
    );
  }
  if (status === 503) {
    return new CombinedVerificationServiceError(
      "Combined verification service or audit logging is currently unavailable. Access was rejected safely; please retry shortly.",
      503
    );
  }
  if (status === 500) {
    return new CombinedVerificationServiceError(
      "Combined authentication encountered an unexpected internal error. Please try again later.",
      500
    );
  }

  if (!status) {
    const rawMsg = typeof err?.message === "string" ? err.message.toLowerCase() : "";
    if (rawMsg.includes("timeout")) {
      return new CombinedVerificationServiceError(
        "Combined verification request timed out. Please retry.",
        504
      );
    }
    return new CombinedVerificationServiceError(
      "Unable to reach the combined authentication service. Check your network connection and try again."
    );
  }

  return new CombinedVerificationServiceError(
    "Combined authentication could not be completed. Please try again.",
    status
  );
}

export const biometricsService = {
  /**
   * Submit 3 to 10 acoustic recordings for ECAPA-TDNN feature extraction and profile centroid aggregation.
   * Maps to FastAPI POST /api/v1/biometrics/enroll.
   */
  async enrollVoice(files: File[], deviceInfo?: string): Promise<EnrollmentResponse> {
    const formData = new FormData();
    files.forEach((file) => {
      formData.append("files", file);
    });
    if (deviceInfo) {
      formData.append("device_info", deviceInfo);
    }

    const res = await apiClient.post("/api/v1/biometrics/enroll", formData, {
      timeout: 60000, // 60s timeout for neural embedding extraction
    });
    return res.data.data || res.data;
  },

  /**
   * Submit single acoustic probe recording for live 1:1 speaker verification evaluation.
   * Maps to FastAPI POST /api/v1/biometrics/verify.
   */
  async verifyVoice(file: File): Promise<VerificationResponse> {
    const formData = new FormData();
    formData.append("file", file);

    const res = await apiClient.post("/api/v1/biometrics/verify", formData, {
      timeout: 30000, // 30s timeout for model inference
    });
    return res.data.data || res.data;
  },

  async verifyCombined(file: File): Promise<CombinedVerificationResponse> {
    const validationErr = validateAntiSpoofAudioFile(file);
    if (validationErr) {
      throw new CombinedVerificationServiceError(validationErr, 400);
    }

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await apiClient.post(
        "/api/v1/biometrics/verify-combined",
        formData,
        {
          timeout: 45000, // Combined ECAPA + LCNN inference + fail-closed audit persistence
        }
      );
      const payload = res?.data?.data ?? res?.data;
      if (!isValidCombinedResponse(payload)) {
        throw new CombinedVerificationServiceError(
          "Received an unexpected response format from the combined authentication endpoint."
        );
      }
      return payload;
    } catch (err: any) {
      if (err instanceof CombinedVerificationServiceError) {
        throw err;
      }
      throw mapCombinedHttpError(err);
    }
  },

  /**
   * Retrieve active voiceprint profile and acoustic sample metadata.
   * Maps to FastAPI GET /api/v1/biometrics/profile.
   */
  async getProfile(): Promise<VoiceProfileDetailResponse | null> {
    try {
      const res = await apiClient.get("/api/v1/biometrics/profile");
      return res.data.data || res.data;
    } catch (err: any) {
      if (err.status === 404) {
        return null;
      }
      throw err;
    }
  },

  /**
   * Retrieve all historical voice profiles (ACTIVE and REVOKED).
   * Maps to FastAPI GET /api/v1/biometrics/profile/history.
   */
  async getProfileHistory(params?: {
    skip?: number;
    limit?: number;
  }): Promise<VoiceProfile[]> {
    const res = await apiClient.get("/api/v1/biometrics/profile/history", { params });
    return res.data.data || res.data;
  },

  /**
   * Re-enroll voiceprint: deactivates prior profile, shreds vector container, and enrolls new centroid.
   * Maps to FastAPI POST /api/v1/biometrics/profile/re-enroll.
   */
  async reEnrollVoice(files: File[]): Promise<ReEnrollmentResponse> {
    const formData = new FormData();
    files.forEach((file) => {
      formData.append("files", file);
    });

    const res = await apiClient.post("/api/v1/biometrics/profile/re-enroll", formData, {
      timeout: 60000,
    });
    return res.data.data || res.data;
  },

  /**
   * Permanently revoke voice profile with NIST SP 800-88 cryptographic shredding.
   * Maps to FastAPI DELETE /api/v1/biometrics/profile.
   */
  async revokeProfile(): Promise<RevocationResponse> {
    const res = await apiClient.delete("/api/v1/biometrics/profile");
    return res.data.data || res.data;
  },

  /**
   * Retrieve paginated history of verification evaluation attempts with filters.
   * Maps to FastAPI GET /api/v1/biometrics/verification-history.
   */
  async getVerificationHistory(params?: {
    skip?: number;
    limit?: number;
    decision?: "MATCH" | "NO_MATCH";
    start_date?: string;
    end_date?: string;
    order?: "asc" | "desc";
  }): Promise<VerificationHistoryResponse> {
    const res = await apiClient.get("/api/v1/biometrics/verification-history", { params });
    return res.data.data || res.data;
  },
};
