import { apiClient } from "@/lib/api/client";
import { AntiSpoofCheckResponse, AntiSpoofHealthResponse } from "@/types";

const MAX_ANTISPOOF_UPLOAD_BYTES = 10 * 1024 * 1024;

const ALLOWED_EXTENSIONS = [".wav", ".flac"];
const ALLOWED_MIME_TYPES = new Set([
  "audio/wav",
  "audio/x-wav",
  "audio/wave",
  "audio/vnd.wave",
  "audio/flac",
  "audio/x-flac",
]);

export class AntiSpoofServiceError extends Error {
  status?: number;

  constructor(message: string, status?: number) {
    super(message);
    this.name = "AntiSpoofServiceError";
    this.status = status;
  }
}

export function validateAntiSpoofAudioFile(file: File | null | undefined): string | null {
  if (!file) {
    return "Please record or select a WAV or FLAC audio file first.";
  }
  if (file.size === 0) {
    return "The selected audio recording is empty (0 bytes). Please capture or upload a valid recording.";
  }

  const lowerName = (file.name || "").toLowerCase();
  const hasAllowedExt = ALLOWED_EXTENSIONS.some((ext) => lowerName.endsWith(ext));
  const mime = (file.type || "").toLowerCase();
  const hasAllowedMime = mime === "" || ALLOWED_MIME_TYPES.has(mime);

  if (!hasAllowedExt && !ALLOWED_MIME_TYPES.has(mime)) {
    return "Unsupported audio format. Please provide a WAV (.wav) or FLAC (.flac) file.";
  }
  if (hasAllowedExt && mime !== "" && !hasAllowedMime) {
    return "Unsupported audio MIME type. Please provide a valid WAV or FLAC file.";
  }

  return null;
}

function isValidCheckResponse(payload: unknown): payload is AntiSpoofCheckResponse {
  if (!payload || typeof payload !== "object") return false;
  const p = payload as Record<string, unknown>;
  return (
    (p.prediction === "bonafide" || p.prediction === "spoof") &&
    (p.predicted_class === 0 || p.predicted_class === 1) &&
    typeof p.is_spoof === "boolean" &&
    typeof p.bonafide_score === "number" &&
    Number.isFinite(p.bonafide_score) &&
    typeof p.spoof_score === "number" &&
    Number.isFinite(p.spoof_score) &&
    typeof p.processing_time_ms === "number" &&
    typeof p.model_identifier === "string"
  );
}

function isValidHealthResponse(payload: unknown): payload is AntiSpoofHealthResponse {
  if (!payload || typeof payload !== "object") return false;
  const p = payload as Record<string, unknown>;
  return (
    typeof p.status === "string" &&
    typeof p.model_identifier === "string" &&
    typeof p.checkpoint_exists === "boolean" &&
    typeof p.normalization_exists === "boolean" &&
    typeof p.replay_detection_supported === "boolean"
  );
}

function mapAntiSpoofHttpError(err: any): AntiSpoofServiceError {
  const status: number | undefined = err?.status ?? err?.response?.status;

  if (status === 401) {
    return new AntiSpoofServiceError(
      "Your session has expired. Please log in again to run anti-spoofing analysis.",
      401
    );
  }
  if (status === 400) {
    return new AntiSpoofServiceError(
      "The uploaded audio file is invalid or unsupported. Please use a valid 16 kHz WAV or FLAC recording (at least 0.25s).",
      400
    );
  }
  if (status === 413) {
    return new AntiSpoofServiceError(
      `The uploaded audio file is too large (maximum ${(MAX_ANTISPOOF_UPLOAD_BYTES / (1024 * 1024)).toFixed(0)} MB allowed).`,
      413
    );
  }
  if (status === 503) {
    return new AntiSpoofServiceError(
      "Anti-spoofing analysis is temporarily unavailable right now.",
      503
    );
  }
  if (status === 504) {
    return new AntiSpoofServiceError(
      "Anti-spoofing analysis timed out. Please retry with a shorter recording.",
      504
    );
  }
  if (status === 500) {
    return new AntiSpoofServiceError(
      "An internal anti-spoofing inference error occurred. Please try again later.",
      500
    );
  }

  // Network error, CORS block, offline state, or client Axios timeout
  if (!status) {
    const rawMsg = typeof err?.message === "string" ? err.message.toLowerCase() : "";
    if (rawMsg.includes("timeout")) {
      return new AntiSpoofServiceError(
        "Anti-spoofing request timed out. Please retry.",
        504
      );
    }
    return new AntiSpoofServiceError(
      "Unable to reach the anti-spoofing service. Check your network connection and try again."
    );
  }

  return new AntiSpoofServiceError(
    "Anti-spoofing analysis could not be completed. Please try again.",
    status
  );
}

export const antispoofService = {
  /**
   * Submit WAV or FLAC audio to the independent LFCC + LCNN anti-spoofing endpoint.
   * Maps to FastAPI POST /api/v1/antispoof/check.
   */
  async checkAntiSpoof(file: File): Promise<AntiSpoofCheckResponse> {
    const validationErr = validateAntiSpoofAudioFile(file);
    if (validationErr) {
      throw new AntiSpoofServiceError(validationErr, 400);
    }

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await apiClient.post("/api/v1/antispoof/check", formData, {
        timeout: 35000,
      });
      const payload = res?.data?.data ?? res?.data;
      if (!isValidCheckResponse(payload)) {
        throw new AntiSpoofServiceError(
          "Received an unexpected response format from the anti-spoofing service."
        );
      }
      return payload;
    } catch (err: any) {
      if (err instanceof AntiSpoofServiceError) {
        throw err;
      }
      throw mapAntiSpoofHttpError(err);
    }
  },

  /**
   * Check anti-spoofing artifact readiness without loading weights or exposing paths.
   * Maps to FastAPI GET /api/v1/antispoof/health.
   */
  async getAntiSpoofHealth(): Promise<AntiSpoofHealthResponse> {
    try {
      const res = await apiClient.get("/api/v1/antispoof/health", {
        timeout: 5000,
      });
      const payload = res?.data?.data ?? res?.data;
      if (!isValidHealthResponse(payload)) {
        throw new AntiSpoofServiceError(
          "Unexpected anti-spoofing health response format."
        );
      }
      return payload;
    } catch (err: any) {
      if (err instanceof AntiSpoofServiceError) {
        throw err;
      }
      throw new AntiSpoofServiceError(
        "Anti-spoofing service status could not be verified.",
        err?.status ?? err?.response?.status
      );
    }
  },
};
