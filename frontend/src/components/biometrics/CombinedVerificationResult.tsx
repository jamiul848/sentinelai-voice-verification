"use client";

import React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Cpu,
  Fingerprint,
  FlaskConical,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  ShieldX,
} from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { CombinedVerificationResponse } from "@/types";
import { cn, formatDateTime, formatLatency, formatPercent, formatScore } from "@/lib/utils";

const EXPERIMENTAL_DISCLAIMER =
  "Combined authentication uses a preliminary anti-spoofing model trained on a balanced subset of ASVspoof 2019 Logical Access data. Full benchmark validation has not been completed. Physical replay attack detection is not supported.";

interface CombinedVerificationResultProps {
  result: CombinedVerificationResponse;
  onReset: () => void;
}

const REASON_LABELS: Record<CombinedVerificationResponse["reason"], string> = {
  ALL_CHECKS_PASSED:
    "Speaker identity matched and anti-spoofing classified the audio as bona fide speech.",
  SPEAKER_MISMATCH:
    "Anti-spoofing passed, but the speaker voice did not match the enrolled biometric template.",
  SPOOF_DETECTED:
    "Speaker similarity check alone was insufficient because anti-spoofing flagged the sample as synthetic or spoofed speech.",
  BOTH_CHECKS_FAILED:
    "Both speaker verification (mismatch) and anti-spoofing (spoof detected) failed.",
  SERVICE_UNAVAILABLE:
    "One or both required biometric engines failed, timed out, or were unavailable. Access is rejected under fail-closed policy.",
};

export function CombinedVerificationResult({
  result,
  onReset,
}: CombinedVerificationResultProps) {
  const isAccepted =
    result.authenticated && result.final_decision === "ACCEPT";
  const isUnavailable =
    !isAccepted &&
    (result.reason === "SERVICE_UNAVAILABLE" ||
      result.speaker_status !== "COMPLETED" ||
      result.antispoof_status !== "COMPLETED");

  const finalHeadline = isAccepted
    ? "AUTHENTICATION SUCCESSFUL"
    : isUnavailable
      ? "AUTHENTICATION UNAVAILABLE"
      : "AUTHENTICATION REJECTED";

  const speakerBadgeVariant =
    result.speaker_decision === "MATCH"
      ? "success"
      : result.speaker_decision === "NO_MATCH"
        ? "destructive"
        : "warning";

  const antiSpoofBadgeVariant =
    result.antispoof_decision === "BONAFIDE"
      ? "success"
      : result.antispoof_decision === "SPOOF"
        ? "destructive"
        : "warning";

  const bonafidePct =
    result.bonafide_score !== null && Number.isFinite(result.bonafide_score)
      ? Math.max(0, Math.min(100, result.bonafide_score * 100))
      : 0;
  const spoofPct =
    result.spoof_score !== null && Number.isFinite(result.spoof_score)
      ? Math.max(0, Math.min(100, result.spoof_score * 100))
      : 0;

  return (
    <div className="space-y-4">
      {/* Section C: Final Backend Authentication Decision */}
      <Card
        className={cn(
          "overflow-hidden border-2 shadow-sm",
          isAccepted
            ? "border-emerald-500/40 bg-white dark:bg-slate-900"
            : isUnavailable
              ? "border-amber-500/40 bg-white dark:bg-slate-900"
              : "border-rose-500/40 bg-white dark:bg-slate-900"
        )}
        aria-label="Final Authentication Decision"
      >
        <div
          className={cn(
            "px-6 py-4 flex flex-wrap items-center justify-between gap-3 border-b",
            isAccepted
              ? "bg-emerald-50 dark:bg-emerald-950/30 border-emerald-500/20"
              : isUnavailable
                ? "bg-amber-50 dark:bg-amber-950/30 border-amber-500/20"
                : "bg-rose-50 dark:bg-rose-950/30 border-rose-500/20"
          )}
        >
          <div className="flex items-center gap-3">
            <div
              className={cn(
                "w-11 h-11 rounded-full flex items-center justify-center shrink-0",
                isAccepted
                  ? "bg-emerald-600 text-white"
                  : isUnavailable
                    ? "bg-amber-600 text-white"
                    : "bg-rose-600 text-white"
              )}
            >
              {isAccepted ? (
                <ShieldCheck className="w-6 h-6" />
              ) : isUnavailable ? (
                <ShieldAlert className="w-6 h-6" />
              ) : (
                <ShieldX className="w-6 h-6" />
              )}
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  Final Authentication Decision
                </span>
                <Badge variant="warning" className="gap-1 text-[10px] uppercase">
                  <FlaskConical className="w-3 h-3" />
                  Experimental
                </Badge>
              </div>
              <h2
                className={cn(
                  "text-lg font-extrabold tracking-tight",
                  isAccepted
                    ? "text-emerald-800 dark:text-emerald-300"
                    : isUnavailable
                      ? "text-amber-800 dark:text-amber-300"
                      : "text-rose-800 dark:text-rose-300"
                )}
              >
                {finalHeadline}
              </h2>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Badge
              variant={
                isAccepted ? "success" : isUnavailable ? "warning" : "destructive"
              }
              className="text-xs px-2.5 py-0.5 font-semibold"
            >
              {result.final_decision} · {result.reason}
            </Badge>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={onReset}
              className="gap-1.5 text-xs font-semibold"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Verify Again</span>
            </Button>
          </div>
        </div>

        <div className="p-6 space-y-5">
          <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">
            {REASON_LABELS[result.reason]}
          </p>

          {/* Split Module Breakdown: Section A (Speaker Verification) & Section B (Anti-Spoofing) */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Section A: Speaker Verification — ECAPA-TDNN */}
            <section
              aria-label="Speaker Verification — ECAPA-TDNN"
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 p-4 space-y-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Fingerprint className="w-4 h-4 text-blue-600 dark:text-blue-400 shrink-0" />
                  <div>
                    <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900 dark:text-slate-100">
                      Speaker Verification — ECAPA-TDNN
                    </h3>
                    <p className="text-[11px] text-slate-500 dark:text-slate-400">
                      Module status: {result.speaker_status}
                    </p>
                  </div>
                </div>
                <Badge variant={speakerBadgeVariant} className="font-mono text-xs">
                  {result.speaker_decision}
                </Badge>
              </div>

              <div className="grid grid-cols-2 gap-3 pt-1">
                <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-2.5">
                  <p className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                    Cosine Similarity
                  </p>
                  <p className="text-base font-bold font-mono text-slate-900 dark:text-slate-100 mt-0.5">
                    {result.speaker_similarity_score !== null
                      ? formatScore(result.speaker_similarity_score, 4)
                      : "N/A"}
                  </p>
                  <p className="text-[10px] text-slate-400 dark:text-slate-500 mt-0.5">
                    Similarity score (not a probability)
                  </p>
                </div>

                <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-2.5">
                  <p className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                    Applied Threshold
                  </p>
                  <p className="text-base font-bold font-mono text-slate-900 dark:text-slate-100 mt-0.5">
                    {result.speaker_applied_threshold !== null
                      ? formatScore(result.speaker_applied_threshold, 4)
                      : "N/A"}
                  </p>
                  <p className="text-[10px] text-slate-400 dark:text-slate-500 mt-0.5">
                    {result.speaker_threshold_version || "Default threshold"}
                  </p>
                </div>
              </div>
            </section>

            {/* Section B: Anti-Spoofing — LFCC + LCNN */}
            <section
              aria-label="Anti-Spoofing — LFCC + LCNN"
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 p-4 space-y-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Cpu className="w-4 h-4 text-indigo-600 dark:text-indigo-400 shrink-0" />
                  <div>
                    <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900 dark:text-slate-100">
                      Anti-Spoofing — LFCC + LCNN
                    </h3>
                    <p className="text-[11px] text-slate-500 dark:text-slate-400">
                      Module status: {result.antispoof_status}
                    </p>
                  </div>
                </div>
                <Badge variant={antiSpoofBadgeVariant} className="font-mono text-xs">
                  {result.antispoof_decision === "BONAFIDE"
                    ? "Bona fide"
                    : result.antispoof_decision === "SPOOF"
                      ? "Spoof"
                      : result.antispoof_decision}
                </Badge>
              </div>

              {result.bonafide_score !== null && result.spoof_score !== null ? (
                <div className="space-y-2.5 pt-1">
                  <div>
                    <div className="flex items-center justify-between text-xs mb-1">
                      <span className="font-medium text-slate-700 dark:text-slate-300">
                        Bona fide probability
                      </span>
                      <span className="font-mono font-bold text-emerald-600 dark:text-emerald-400">
                        {formatPercent(result.bonafide_score, 1)}
                      </span>
                    </div>
                    <div className="w-full h-2 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                      <div
                        className="h-full bg-emerald-500 rounded-full transition-all"
                        style={{ width: `${bonafidePct}%` }}
                        role="progressbar"
                        aria-label="Combined bona fide probability"
                        aria-valuenow={Math.round(bonafidePct)}
                        aria-valuemin={0}
                        aria-valuemax={100}
                      />
                    </div>
                  </div>

                  <div>
                    <div className="flex items-center justify-between text-xs mb-1">
                      <span className="font-medium text-slate-700 dark:text-slate-300">
                        Spoof probability
                      </span>
                      <span className="font-mono font-bold text-rose-600 dark:text-rose-400">
                        {formatPercent(result.spoof_score, 1)}
                      </span>
                    </div>
                    <div className="w-full h-2 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                      <div
                        className="h-full bg-rose-500 rounded-full transition-all"
                        style={{ width: `${spoofPct}%` }}
                        role="progressbar"
                        aria-label="Combined spoof probability"
                        aria-valuenow={Math.round(spoofPct)}
                        aria-valuemin={0}
                        aria-valuemax={100}
                      />
                    </div>
                  </div>

                  <p className="text-[10px] text-slate-400 dark:text-slate-500">
                    Raw softmax probabilities from preliminary LCNN (not calibrated real-world confidence).
                  </p>
                </div>
              ) : (
                <div className="rounded-lg border border-amber-200 dark:border-amber-900/50 bg-amber-50/70 dark:bg-amber-950/30 p-3 text-xs text-amber-800 dark:text-amber-200">
                  Anti-spoofing probability scores are unavailable for this attempt ({result.antispoof_status}).
                </div>
              )}
            </section>
          </div>

          {/* Execution & Audit Telemetry */}
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400 pt-2 border-t border-slate-200 dark:border-slate-800">
            <div className="flex flex-wrap items-center gap-3">
              <span className="inline-flex items-center gap-1.5">
                <Clock className="w-3.5 h-3.5" />
                Total latency: {formatLatency(result.processing_time_ms)}
              </span>
              {result.audit_recorded && (
                <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400 font-medium">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  Audit Recorded
                </span>
              )}
              <span className="font-mono text-[11px]">
                Models:{" "}
                {Object.values(result.model_identifiers || {}).join(" + ") ||
                  "ECAPA-TDNN + LCNN"}
              </span>
            </div>
            <span>{formatDateTime(result.timestamp)}</span>
          </div>

          {/* Mandatory Always-Visible Experimental Research Disclaimer */}
          <div
            role="note"
            aria-label="Experimental Combined Authentication Research Disclaimer"
            className="flex items-start gap-2.5 rounded-lg border border-amber-300/70 dark:border-amber-800/70 bg-amber-50/70 dark:bg-amber-950/30 px-3.5 py-3 text-xs text-amber-950 dark:text-amber-200 leading-relaxed"
          >
            <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold mb-0.5">
                Experimental Combined Authentication Notice
              </p>
              <p>{EXPERIMENTAL_DISCLAIMER}</p>
            </div>
          </div>
        </div>
      </Card>
    </div>
  );
}
