import { useMutation, useQuery } from "@tanstack/react-query";
import { antispoofService } from "@/services/antispoof.service";
import { useDemoStore } from "@/store/useDemoStore";
import { AntiSpoofCheckResponse, AntiSpoofHealthResponse } from "@/types";

export const ANTISPOOF_QUERY_KEYS = {
  health: ["antispoof", "health"] as const,
};

export type AntiSpoofAvailabilityState = "checking" | "available" | "unavailable";

export function resolveAntiSpoofAvailability(
  health: AntiSpoofHealthResponse | undefined,
  isLoading: boolean,
  isError: boolean
): AntiSpoofAvailabilityState {
  if (isLoading) return "checking";
  if (isError || !health) return "unavailable";
  if (
    health.status === "available" &&
    health.checkpoint_exists === true &&
    health.normalization_exists === true
  ) {
    return "available";
  }
  return "unavailable";
}

/**
 * Query hook inspecting anti-spoofing artifact readiness without repetitive polling.
 */
export function useAntiSpoofHealth() {
  const isDemoMode = useDemoStore((s) => s.isDemoMode);

  return useQuery<AntiSpoofHealthResponse>({
    queryKey: [...ANTISPOOF_QUERY_KEYS.health, isDemoMode],
    queryFn: async () => {
      if (isDemoMode) {
        return {
          status: "missing_artifacts",
          model_identifier: "lcnn-lfcc-asvspoof2019-la-preliminary",
          checkpoint_exists: false,
          normalization_exists: false,
          is_loaded: false,
          device: "unavailable",
          trained_scope: "preliminary_asvspoof2019_la_balanced_subset",
          replay_detection_supported: false,
        };
      }
      return await antispoofService.getAntiSpoofHealth();
    },
    staleTime: 60 * 1000,
    refetchOnWindowFocus: false,
    retry: false,
  });
}

/**
 * Mutation hook executing independent LFCC + LCNN anti-spoofing analysis.
 */
export function useAntiSpoofCheck() {
  return useMutation<AntiSpoofCheckResponse, Error, File>({
    mutationFn: async (file: File) => {
      return await antispoofService.checkAntiSpoof(file);
    },
  });
}
