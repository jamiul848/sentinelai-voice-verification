import { beforeEach, describe, expect, it, vi } from "vitest";
import { antispoofService, AntiSpoofServiceError } from "@/services/antispoof.service";
import { resolveAntiSpoofAvailability } from "@/hooks/useAntiSpoof";
import { apiClient } from "@/lib/api/client";

vi.mock("@/lib/api/client", () => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
  },
}));

describe("Phase 2A - Anti-Spoofing Service API & Health Contracts", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("uploads WAV using FormData field 'file' without overriding Content-Type", async () => {
    const wav = new File(["wav-bytes"], "probe.wav", { type: "audio/wav" });
    (apiClient.post as any).mockResolvedValueOnce({
      data: {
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
        scope_notice: "Preliminary LA model.",
      },
    });

    const res = await antispoofService.checkAntiSpoof(wav);

    expect(apiClient.post).toHaveBeenCalledTimes(1);
    const [url, body, config] = (apiClient.post as any).mock.calls[0];
    expect(url).toBe("/api/v1/antispoof/check");
    expect(body instanceof FormData).toBe(true);
    expect(body.get("file")).toBeTruthy();
    expect(config?.headers?.["Content-Type"]).toBeUndefined();
    expect(res.prediction).toBe("bonafide");
    expect(res.bonafide_score).toBe(0.942);
  });

  it("supports FLAC uploads cleanly", async () => {
    const flac = new File(["flac-bytes"], "probe.flac", { type: "audio/flac" });
    (apiClient.post as any).mockResolvedValueOnce({
      data: {
        prediction: "spoof",
        predicted_class: 1,
        is_spoof: true,
        bonafide_score: 0.123,
        spoof_score: 0.877,
        processing_time_ms: 52.0,
        audio_duration_sec: 4.0,
        input_shape: [1, 1, 60, 800],
        model_identifier: "lcnn-lfcc-asvspoof2019-la-preliminary",
        trained_scope: "preliminary_asvspoof2019_la_balanced_subset",
        replay_detection_supported: false,
        scope_notice: "Preliminary LA model.",
      },
    });

    const res = await antispoofService.checkAntiSpoof(flac);
    expect(res.prediction).toBe("spoof");
    expect(res.predicted_class).toBe(1);
    expect(res.is_spoof).toBe(true);
  });

  it("rejects empty recordings and unsupported formats client-side before sending", async () => {
    const emptyWav = new File([], "empty.wav", { type: "audio/wav" });
    await expect(antispoofService.checkAntiSpoof(emptyWav)).rejects.toMatchObject({
      status: 400,
    });

    const mp3 = new File(["mp3"], "clip.mp3", { type: "audio/mpeg" });
    await expect(antispoofService.checkAntiSpoof(mp3)).rejects.toMatchObject({
      status: 400,
    });
    expect(apiClient.post).not.toHaveBeenCalled();
  });

  it.each([
    [400, /invalid or unsupported/i],
    [401, /session has expired/i],
    [413, /too large/i],
    [500, /internal anti-spoofing inference error/i],
    [503, /temporarily unavailable/i],
    [504, /timed out/i],
  ])("maps HTTP %i responses to sanitized user-facing messages", async (status, pattern) => {
    const wav = new File(["wav"], "probe.wav", { type: "audio/wav" });
    const err = Object.assign(new Error("SECRET_SERVER_PATH:/var/model.pth"), { status });
    (apiClient.post as any).mockRejectedValueOnce(err);

    await expect(antispoofService.checkAntiSpoof(wav)).rejects.toThrow(pattern);
    // Ensure internal message is never leaked
    try {
      (apiClient.post as any).mockRejectedValueOnce(err);
      await antispoofService.checkAntiSpoof(wav);
    } catch (caught: any) {
      expect(caught).toBeInstanceOf(AntiSpoofServiceError);
      expect(caught.status).toBe(status);
      expect(caught.message).not.toContain("SECRET_SERVER_PATH");
      expect(caught.message).not.toContain("model.pth");
    }
  });

  it("handles network failures and unexpected API payloads safely", async () => {
    const wav = new File(["wav"], "probe.wav", { type: "audio/wav" });
    (apiClient.post as any).mockRejectedValueOnce(new Error("Network Error"));
    await expect(antispoofService.checkAntiSpoof(wav)).rejects.toThrow(/network connection/i);

    (apiClient.post as any).mockResolvedValueOnce({ data: { unexpected: true } });
    await expect(antispoofService.checkAntiSpoof(wav)).rejects.toThrow(/unexpected response format/i);
  });

  it("follows actual health response schema when resolving availability", async () => {
    expect(resolveAntiSpoofAvailability(undefined, true, false)).toBe("checking");
    expect(resolveAntiSpoofAvailability(undefined, false, true)).toBe("unavailable");

    // HTTP 200 with missing_artifacts MUST NOT report available
    expect(
      resolveAntiSpoofAvailability(
        {
          status: "missing_artifacts",
          model_identifier: "lcnn-lfcc-asvspoof2019-la-preliminary",
          checkpoint_exists: false,
          normalization_exists: true,
          is_loaded: false,
          device: "cpu",
          trained_scope: "preliminary_asvspoof2019_la_balanced_subset",
          replay_detection_supported: false,
        },
        false,
        false
      )
    ).toBe("unavailable");

    expect(
      resolveAntiSpoofAvailability(
        {
          status: "available",
          model_identifier: "lcnn-lfcc-asvspoof2019-la-preliminary",
          checkpoint_exists: true,
          normalization_exists: true,
          is_loaded: false,
          device: "cpu",
          trained_scope: "preliminary_asvspoof2019_la_balanced_subset",
          replay_detection_supported: false,
        },
        false,
        false
      )
    ).toBe("available");
  });
});
