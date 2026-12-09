import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import VerificationPage from "@/app/(dashboard)/verification/page";
import { AntiSpoofResult } from "@/components/antispoof/AntiSpoofResult";
import { consentService } from "@/lib/api/services/consent.service";
import { biometricsService } from "@/lib/api/services/biometrics.service";
import { antispoofService, AntiSpoofServiceError } from "@/services/antispoof.service";
import { useDemoStore } from "@/store/useDemoStore";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/verification",
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/lib/api/services/consent.service", () => ({
  consentService: {
    getStatus: vi.fn(),
  },
}));

vi.mock("@/lib/api/services/biometrics.service", () => ({
  biometricsService: {
    getProfile: vi.fn(),
    verifyVoice: vi.fn(),
  },
}));

vi.mock("@/services/antispoof.service", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/antispoof.service")>();
  return {
    ...actual,
    antispoofService: {
      checkAntiSpoof: vi.fn(),
      getAntiSpoofHealth: vi.fn(),
    },
  };
});

vi.mock("@/components/voice/AudioRecorder", () => ({
  AudioRecorder: ({ onRecordingComplete, sampleLabel }: any) => (
    <div data-testid="mock-audio-recorder">
      <span>{sampleLabel}</span>
      <button
        type="button"
        onClick={() => {
          const fakeProbe = new File(["fake-probe-wav"], "probe.wav", { type: "audio/wav" });
          onRecordingComplete(fakeProbe);
        }}
      >
        Simulate Record Probe
      </button>
    </div>
  ),
}));

const BASE_HEALTH_AVAILABLE = {
  status: "available",
  model_identifier: "lcnn-lfcc-asvspoof2019-la-preliminary",
  checkpoint_exists: true,
  normalization_exists: true,
  is_loaded: false,
  device: "cpu",
  trained_scope: "preliminary_asvspoof2019_la_balanced_subset",
  replay_detection_supported: false,
};

function renderPage(queryClient: QueryClient) {
  return render(
    <QueryClientProvider client={queryClient}>
      <VerificationPage />
    </QueryClientProvider>
  );
}

describe("Phase 2A - AntiSpoofResult Component & Verification Page Integration", () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    vi.clearAllMocks();
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    useDemoStore.setState({ isDemoMode: false });

    (consentService.getStatus as any).mockResolvedValue({ has_active_consent: true });
    (biometricsService.getProfile as any).mockResolvedValue({
      id: "prof-active-1",
      status: "ACTIVE",
      sample_count: 3,
    });
    (antispoofService.getAntiSpoofHealth as any).mockResolvedValue(BASE_HEALTH_AVAILABLE);
  });

  it("renders bona fide result, exact percentage scores, processing info, and visible disclaimer", () => {
    render(
      <AntiSpoofResult
        result={{
          prediction: "bonafide",
          predicted_class: 0,
          is_spoof: false,
          bonafide_score: 0.942,
          spoof_score: 0.058,
          processing_time_ms: 48.2,
          audio_duration_sec: 3.1,
          input_shape: [1, 1, 60, 800],
          model_identifier: "lcnn-lfcc-asvspoof2019-la-preliminary",
          trained_scope: "preliminary_asvspoof2019_la_balanced_subset",
          replay_detection_supported: false,
          scope_notice: "Preliminary ASVspoof 2019 LA-trained LCNN model (balanced subset).",
        }}
      />
    );

    expect(screen.getByText(/Anti-Spoofing Analysis — LFCC \+ LCNN/i)).toBeInTheDocument();
    expect(screen.getByText(/^Bona fide$/i)).toBeInTheDocument();
    expect(screen.getByText("94.2%")).toBeInTheDocument();
    expect(screen.getByText("5.8%")).toBeInTheDocument();
    expect(screen.getByText("48 ms")).toBeInTheDocument();
    expect(screen.getByText("lcnn-lfcc-asvspoof2019-la-preliminary")).toBeInTheDocument();

    const disclaimer = screen.getByTestId("antispoof-disclaimer");
    expect(disclaimer).toBeVisible();
    expect(disclaimer).toHaveTextContent(
      /Preliminary anti-spoofing model trained on a balanced subset of ASVspoof 2019 Logical Access data/i
    );
    expect(disclaimer).toHaveTextContent(/does not support physical replay attack detection/i);
  });

  it("renders spoof prediction and percentage bars cleanly", () => {
    render(
      <AntiSpoofResult
        result={{
          prediction: "spoof",
          predicted_class: 1,
          is_spoof: true,
          bonafide_score: 0.123,
          spoof_score: 0.877,
          processing_time_ms: 61.4,
          audio_duration_sec: 2.5,
          input_shape: [1, 1, 60, 800],
          model_identifier: "lcnn-lfcc-asvspoof2019-la-preliminary",
          trained_scope: "preliminary_asvspoof2019_la_balanced_subset",
          replay_detection_supported: false,
          scope_notice: "Preliminary ASVspoof 2019 LA-trained LCNN model.",
        }}
      />
    );

    expect(screen.getByText(/^Spoof$/i)).toBeInTheDocument();
    expect(screen.getByText("12.3%")).toBeInTheDocument();
    expect(screen.getByText("87.7%")).toBeInTheDocument();
    expect(screen.getByTestId("antispoof-disclaimer")).toBeVisible();
  });

  it("displays Unavailable health badge without blocking ECAPA verification", async () => {
    (antispoofService.getAntiSpoofHealth as any).mockResolvedValueOnce({
      ...BASE_HEALTH_AVAILABLE,
      status: "missing_artifacts",
      checkpoint_exists: false,
    });
    (biometricsService.verifyVoice as any).mockResolvedValueOnce({
      verification_id: "verif-independent-1",
      decision: "MATCH",
      is_match: true,
      similarity_score: 0.88,
      applied_threshold: 0.405898,
      processing_time_ms: 210,
      model_identifier: "speechbrain/spkrec-ecapa-voxceleb",
      threshold_version: "v1.0.0",
      timestamp: "2026-12-09T10:00:00Z",
    });
    (antispoofService.checkAntiSpoof as any).mockRejectedValueOnce(
      new AntiSpoofServiceError("Anti-spoofing analysis is temporarily unavailable right now.", 503)
    );

    renderPage(queryClient);

    expect(await screen.findByText(/Anti-Spoofing: Unavailable/i)).toBeInTheDocument();

    const recordBtn = await screen.findByText(/Simulate Record Probe/i);
    fireEvent.click(recordBtn);
    fireEvent.click(screen.getByRole("button", { name: /Verify Voiceprint/i }));

    // ECAPA MATCH must succeed independently even when anti-spoofing returns 503
    expect(await screen.findByText(/AUTHENTIC MATCH/i)).toBeInTheDocument();
    expect(await screen.findByText(/Anti-Spoofing Analysis Unavailable/i)).toBeInTheDocument();
    expect(screen.getByText(/temporarily unavailable right now/i)).toBeInTheDocument();
  });

  it("sends the same probe audio to both ECAPA and anti-spoofing independently and renders separate cards", async () => {
    (biometricsService.verifyVoice as any).mockResolvedValueOnce({
      verification_id: "verif-both-1",
      decision: "MATCH",
      is_match: true,
      similarity_score: 0.91,
      applied_threshold: 0.405898,
      processing_time_ms: 220,
      model_identifier: "speechbrain/spkrec-ecapa-voxceleb",
      threshold_version: "v1.0.0",
      timestamp: "2026-12-09T10:00:00Z",
    });
    (antispoofService.checkAntiSpoof as any).mockResolvedValueOnce({
      prediction: "spoof",
      predicted_class: 1,
      is_spoof: true,
      bonafide_score: 0.09,
      spoof_score: 0.91,
      processing_time_ms: 55,
      audio_duration_sec: 2.0,
      input_shape: [1, 1, 60, 800],
      model_identifier: "lcnn-lfcc-asvspoof2019-la-preliminary",
      trained_scope: "preliminary_asvspoof2019_la_balanced_subset",
      replay_detection_supported: false,
      scope_notice: "Preliminary LA model.",
    });

    renderPage(queryClient);

    expect(await screen.findByText(/Anti-Spoofing: Available/i)).toBeInTheDocument();
    fireEvent.click(await screen.findByText(/Simulate Record Probe/i));
    fireEvent.click(screen.getByRole("button", { name: /Verify Voiceprint/i }));

    // ECAPA remains independent (still shows AUTHENTIC MATCH without being overridden by Spoof result!)
    expect(await screen.findByText(/AUTHENTIC MATCH/i)).toBeInTheDocument();
    expect(await screen.findByTestId("antispoof-result-card")).toBeInTheDocument();
    expect(screen.getByText(/^Spoof$/i)).toBeInTheDocument();
    expect(screen.getByText("91.0%")).toBeInTheDocument();
    expect(biometricsService.verifyVoice).toHaveBeenCalledTimes(1);
    expect(antispoofService.checkAntiSpoof).toHaveBeenCalledTimes(1);
  });

  it("prevents duplicate submissions while anti-spoofing request is in progress", async () => {
    let resolvePending!: (value: any) => void;
    (antispoofService.checkAntiSpoof as any).mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolvePending = resolve;
        })
    );

    renderPage(queryClient);

    fireEvent.click(await screen.findByText(/Simulate Record Probe/i));
    const analyzeBtn = screen.getByRole("button", { name: /Analyze Anti-Spoof/i });
    fireEvent.click(analyzeBtn);
    fireEvent.click(analyzeBtn);

    await waitFor(() => {
      expect(analyzeBtn).toBeDisabled();
    });
    expect(antispoofService.checkAntiSpoof).toHaveBeenCalledTimes(1);

    resolvePending({
      prediction: "bonafide",
      predicted_class: 0,
      is_spoof: false,
      bonafide_score: 0.85,
      spoof_score: 0.15,
      processing_time_ms: 40,
      audio_duration_sec: 1.5,
      input_shape: [1, 1, 60, 800],
      model_identifier: "lcnn-lfcc-asvspoof2019-la-preliminary",
      trained_scope: "preliminary_asvspoof2019_la_balanced_subset",
      replay_detection_supported: false,
      scope_notice: "Preliminary LA model.",
    });

    expect(await screen.findByText("85.0%")).toBeInTheDocument();
  });

  it("displays user-facing errors cleanly for 400, 413, 504, and network errors", async () => {
    renderPage(queryClient);

    const recordBtn = await screen.findByText(/Simulate Record Probe/i);
    fireEvent.click(recordBtn);

    for (const err of [
      new AntiSpoofServiceError("The uploaded audio file is invalid or unsupported.", 400),
      new AntiSpoofServiceError("The uploaded audio file is too large (maximum 10 MB allowed).", 413),
      new AntiSpoofServiceError("Anti-spoofing analysis timed out.", 504),
      new AntiSpoofServiceError("Unable to reach the anti-spoofing service."),
    ]) {
      (antispoofService.checkAntiSpoof as any).mockRejectedValueOnce(err);
      fireEvent.click(screen.getByRole("button", { name: /Analyze Anti-Spoof/i }));
      expect(await screen.findByText(err.message)).toBeInTheDocument();
    }
  });
});
