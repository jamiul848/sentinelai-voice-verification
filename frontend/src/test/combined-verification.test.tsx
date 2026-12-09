import React from "react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("@/components/voice/AudioRecorder", () => ({
  AudioRecorder: ({
    onRecordingComplete,
    onRecordingReset,
  }: {
    onRecordingComplete: (f: File) => void;
    onRecordingReset?: () => void;
  }) => (
    <div data-testid="mock-audio-recorder">
      <button
        type="button"
        onClick={() =>
          onRecordingComplete(
            new File([new Uint8Array(256)], "probe.wav", { type: "audio/wav" })
          )
        }
      >
        Simulate Probe Recording
      </button>
      <button type="button" onClick={() => onRecordingReset?.()}>
        Reset Recorder
      </button>
    </div>
  ),
}));

import VerificationPage from "@/app/(dashboard)/verification/page";
import { apiClient } from "@/lib/api/client";
import {
  biometricsService,
  CombinedVerificationServiceError,
} from "@/lib/api/services/biometrics.service";
import { consentService } from "@/lib/api/services/consent.service";
import { antispoofService } from "@/services/antispoof.service";
import { useDemoStore } from "@/store/useDemoStore";
import type { CombinedVerificationResponse } from "@/types";

const BASE_COMBINED_RESPONSE: CombinedVerificationResponse = {
  verification_id: "verif-comb-001",
  final_decision: "ACCEPT",
  authenticated: true,
  reason: "ALL_CHECKS_PASSED",
  speaker_decision: "MATCH",
  speaker_is_match: true,
  speaker_similarity_score: 0.7845,
  speaker_applied_threshold: 0.425,
  speaker_threshold_version: "v1.0-eval-calibration",
  speaker_status: "COMPLETED",
  antispoof_decision: "BONAFIDE",
  bonafide_score: 0.92,
  spoof_score: 0.08,
  antispoof_status: "COMPLETED",
  processing_time_ms: 412,
  audio_duration_sec: 2.5,
  model_identifiers: {
    speaker_model: "speechbrain/spkrec-ecapa-voxceleb",
    antispoof_model: "lcnn-lfcc-asvspoof2019-la-preliminary",
  },
  experimental: true,
  trained_scope: "ASVspoof 2019 LA balanced subset",
  replay_detection_supported: false,
  scope_notice:
    "Combined authentication uses a preliminary anti-spoofing model trained on a balanced subset of ASVspoof 2019 Logical Access data. Full benchmark validation has not been completed. Physical replay attack detection is not supported.",
  audit_recorded: true,
  timestamp: "2026-12-09T12:00:00Z",
};

function renderVerificationPage() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <VerificationPage />
    </QueryClientProvider>
  );
}

async function captureProbeAndWaitForButtons() {
  const recordBtn = await screen.findByRole("button", {
    name: /Simulate Probe Recording/i,
  });
  fireEvent.click(recordBtn);
  await screen.findByText(/Probe captured \(probe\.wav\)/i);
}

describe("Combined Speaker Verification + Anti-Spoofing Integration", () => {
  beforeEach(() => {
    useDemoStore.setState({ isDemoMode: false });
    vi.spyOn(biometricsService, "getProfile").mockResolvedValue({
      id: "prof-1",
      user_id: "user-1",
      status: "ACTIVE",
      sample_count: 3,
      mean_pairwise_similarity: 0.89,
      model_identifier: "speechbrain/spkrec-ecapa-voxceleb",
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:00Z",
      enrollment_records: [],
    });
    vi.spyOn(consentService, "getStatus").mockResolvedValue({
      has_active_consent: true,
    });
    vi.spyOn(antispoofService, "getAntiSpoofHealth").mockResolvedValue({
      status: "available",
      model_identifier: "lcnn-lfcc-asvspoof2019-la-preliminary",
      checkpoint_exists: true,
      normalization_exists: true,
      is_loaded: true,
      device: "cpu",
      trained_scope: "ASVspoof 2019 LA balanced subset",
      replay_detection_supported: false,
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("posts multipart FormData with 'file' field to POST /api/v1/biometrics/verify-combined", async () => {
    const postSpy = vi.spyOn(apiClient, "post").mockResolvedValueOnce({
      data: BASE_COMBINED_RESPONSE,
    });

    const probe = new File([new Uint8Array(512)], "combined.wav", {
      type: "audio/wav",
    });
    const res = await biometricsService.verifyCombined(probe);

    expect(postSpy).toHaveBeenCalledTimes(1);
    const [url, body] = postSpy.mock.calls[0];
    expect(url).toBe("/api/v1/biometrics/verify-combined");
    expect(body).toBeInstanceOf(FormData);
    expect((body as FormData).get("file")).toBe(probe);
    expect(res.authenticated).toBe(true);
    expect(res.final_decision).toBe("ACCEPT");
  });

  it("maps 503 audit failure and 504 timeout to sanitized CombinedVerificationServiceError", async () => {
    const postSpy = vi.spyOn(apiClient, "post");

    postSpy.mockRejectedValueOnce({ status: 503, detail: "/internal/pg/connection" });
    await expect(
      biometricsService.verifyCombined(
        new File([new Uint8Array(64)], "a.wav", { type: "audio/wav" })
      )
    ).rejects.toMatchObject({
      name: "CombinedVerificationServiceError",
      status: 503,
      message: expect.stringMatching(/rejected safely/i),
    });

    postSpy.mockRejectedValueOnce({ status: 504 });
    await expect(
      biometricsService.verifyCombined(
        new File([new Uint8Array(64)], "b.wav", { type: "audio/wav" })
      )
    ).rejects.toBeInstanceOf(CombinedVerificationServiceError);
  });

  it("renders AUTHENTICATION SUCCESSFUL, split ECAPA/LCNN metrics, and mandatory verbatim disclaimer", async () => {
    const combinedSpy = vi
      .spyOn(biometricsService, "verifyCombined")
      .mockResolvedValueOnce(BASE_COMBINED_RESPONSE);

    renderVerificationPage();
    await captureProbeAndWaitForButtons();

    fireEvent.click(
      screen.getByRole("button", { name: /Verify Identity \+ Detect Spoof/i })
    );

    await waitFor(() => expect(combinedSpy).toHaveBeenCalledTimes(1));

    expect(
      await screen.findByText("AUTHENTICATION SUCCESSFUL")
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Speaker Verification — ECAPA-TDNN/i)
    ).toBeInTheDocument();
    expect(screen.getByText("0.7845")).toBeInTheDocument();
    expect(screen.getByText(/Anti-Spoofing — LFCC \+ LCNN/i)).toBeInTheDocument();
    expect(screen.getByText("92.0%")).toBeInTheDocument();
    expect(screen.getByText("8.0%")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Combined authentication uses a preliminary anti-spoofing model trained on a balanced subset of ASVspoof 2019 Logical Access data. Full benchmark validation has not been completed. Physical replay attack detection is not supported."
      )
    ).toBeInTheDocument();
  });

  it("renders AUTHENTICATION REJECTED for SPEAKER_MISMATCH", async () => {
    vi.spyOn(biometricsService, "verifyCombined").mockResolvedValueOnce({
      ...BASE_COMBINED_RESPONSE,
      final_decision: "REJECT",
      authenticated: false,
      reason: "SPEAKER_MISMATCH",
      speaker_decision: "NO_MATCH",
      speaker_is_match: false,
      speaker_similarity_score: 0.19,
      antispoof_decision: "BONAFIDE",
    });

    renderVerificationPage();
    await captureProbeAndWaitForButtons();

    fireEvent.click(
      screen.getByRole("button", { name: /Verify Identity \+ Detect Spoof/i })
    );

    expect(
      await screen.findByText("AUTHENTICATION REJECTED")
    ).toBeInTheDocument();
    expect(screen.getByText(/REJECT · SPEAKER_MISMATCH/i)).toBeInTheDocument();
    expect(screen.getByText("NO_MATCH")).toBeInTheDocument();
  });

  it("renders AUTHENTICATION REJECTED for SPOOF_DETECTED even when ECAPA matches", async () => {
    vi.spyOn(biometricsService, "verifyCombined").mockResolvedValueOnce({
      ...BASE_COMBINED_RESPONSE,
      final_decision: "REJECT",
      authenticated: false,
      reason: "SPOOF_DETECTED",
      speaker_decision: "MATCH",
      speaker_is_match: true,
      speaker_similarity_score: 0.72,
      antispoof_decision: "SPOOF",
      bonafide_score: 0.11,
      spoof_score: 0.89,
    });

    renderVerificationPage();
    await captureProbeAndWaitForButtons();

    fireEvent.click(
      screen.getByRole("button", { name: /Verify Identity \+ Detect Spoof/i })
    );

    expect(
      await screen.findByText("AUTHENTICATION REJECTED")
    ).toBeInTheDocument();
    expect(screen.getByText(/REJECT · SPOOF_DETECTED/i)).toBeInTheDocument();
    expect(screen.getByText("Spoof")).toBeInTheDocument();
  });

  it("renders AUTHENTICATION UNAVAILABLE when a model fails or is unavailable", async () => {
    vi.spyOn(biometricsService, "verifyCombined").mockResolvedValueOnce({
      ...BASE_COMBINED_RESPONSE,
      final_decision: "REJECT",
      authenticated: false,
      reason: "SERVICE_UNAVAILABLE",
      antispoof_decision: "UNAVAILABLE",
      antispoof_status: "UNAVAILABLE",
      bonafide_score: null,
      spoof_score: null,
    });

    renderVerificationPage();
    await captureProbeAndWaitForButtons();

    fireEvent.click(
      screen.getByRole("button", { name: /Verify Identity \+ Detect Spoof/i })
    );

    expect(
      await screen.findByText("AUTHENTICATION UNAVAILABLE")
    ).toBeInTheDocument();
    expect(screen.getByText(/REJECT · SERVICE_UNAVAILABLE/i)).toBeInTheDocument();
  });

  it("displays sanitized error alert on 504 timeout or 503 audit failure and prevents duplicate clicks while pending", async () => {
    let resolveDeferred!: (v: CombinedVerificationResponse) => void;
    const pendingPromise = new Promise<CombinedVerificationResponse>((resolve) => {
      resolveDeferred = resolve;
    });

    const combinedSpy = vi
      .spyOn(biometricsService, "verifyCombined")
      .mockReturnValueOnce(pendingPromise)
      .mockRejectedValueOnce(
        new CombinedVerificationServiceError(
          "Combined verification timed out before both checks completed. Please retry with a shorter sample.",
          504
        )
      )
      .mockRejectedValueOnce(
        new CombinedVerificationServiceError(
          "Combined verification service or audit logging is currently unavailable. Access was rejected safely; please retry shortly.",
          503
        )
      );

    renderVerificationPage();
    await captureProbeAndWaitForButtons();

    const combinedBtn = screen.getByRole("button", {
      name: /Verify Identity \+ Detect Spoof/i,
    });
    fireEvent.click(combinedBtn);
    fireEvent.click(combinedBtn);

    await waitFor(() => expect(combinedSpy).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(combinedBtn).toBeDisabled());

    resolveDeferred(BASE_COMBINED_RESPONSE);
    expect(
      await screen.findByText("AUTHENTICATION SUCCESSFUL")
    ).toBeInTheDocument();

    // Reset and simulate 504 timeout error
    fireEvent.click(screen.getByRole("button", { name: /Verify Again/i }));
    await captureProbeAndWaitForButtons();
    fireEvent.click(
      screen.getByRole("button", { name: /Verify Identity \+ Detect Spoof/i })
    );
    expect(
      await screen.findByText(/Combined verification timed out/i)
    ).toBeInTheDocument();

    // Reset and simulate 503 audit persistence failure
    fireEvent.click(screen.getByRole("button", { name: /Dismiss/i }));
    await captureProbeAndWaitForButtons();
    fireEvent.click(
      screen.getByRole("button", { name: /Verify Identity \+ Detect Spoof/i })
    );
    expect(
      await screen.findByText(/audit logging is currently unavailable/i)
    ).toBeInTheDocument();
  });

  it("preserves independent Verify Voiceprint and Analyze Anti-Spoof controls alongside combined auth", async () => {
    const verifySpy = vi
      .spyOn(biometricsService, "verifyVoice")
      .mockResolvedValueOnce({
        verification_id: "ecapa-only-1",
        decision: "MATCH",
        is_match: true,
        similarity_score: 0.65,
        applied_threshold: 0.425,
        model_identifier: "speechbrain/spkrec-ecapa-voxceleb",
        threshold_version: "v1.0",
        processing_time_ms: 140,
        timestamp: "2026-12-09T12:00:00Z",
      });
    const antiSpoofSpy = vi
      .spyOn(antispoofService, "checkAntiSpoof")
      .mockResolvedValueOnce({
        prediction: "bonafide",
        predicted_class: 0,
        is_spoof: false,
        bonafide_score: 0.9,
        spoof_score: 0.1,
        processing_time_ms: 95,
        audio_duration_sec: 2.0,
        input_shape: [1, 1, 60, 800],
        model_identifier: "lcnn-lfcc-asvspoof2019-la-preliminary",
        trained_scope: "ASVspoof 2019 LA balanced subset",
        replay_detection_supported: false,
        scope_notice: "Preliminary balanced subset ASVspoof 2019 LA",
      });

    renderVerificationPage();
    await captureProbeAndWaitForButtons();

    fireEvent.click(
      screen.getByRole("button", { name: /Verify Voiceprint/i })
    );

    expect(await screen.findByText("AUTHENTIC MATCH")).toBeInTheDocument();
    expect(verifySpy).toHaveBeenCalledTimes(1);
    expect(antiSpoofSpy).toHaveBeenCalledTimes(1);
  });
});
