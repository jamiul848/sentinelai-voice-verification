"use client";

import React from "react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { formatLatency, formatPercent } from "@/lib/utils";
import { AntiSpoofCheckResponse } from "@/types";
import {
  AlertCircle,
  AlertTriangle,
  Cpu,
  Info,
  Loader2,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";

interface AntiSpoofResultProps {
  result: AntiSpoofCheckResponse | null;
  isLoading?: boolean;
  error?: string | null;
}

const REQUIRED_RESEARCH_DISCLAIMER =
  "Preliminary anti-spoofing model trained on a balanced subset of ASVspoof 2019 Logical Access data. It has not been validated on the full development/evaluation benchmarks and does not support physical replay attack detection.";

export function AntiSpoofResult({
  result,
  isLoading = false,
  error = null,
}: AntiSpoofResultProps) {
  if (!isLoading && !error && !result) {
    return null;
  }

  const isBonaFide = result?.prediction === "bonafide" && result?.predicted_class === 0;
  const bonafidePct = result ? Math.min(100, Math.max(0, result.bonafide_score * 100)) : 0;
  const spoofPct = result ? Math.min(100, Math.max(0, result.spoof_score * 100)) : 0;

  return (
    <Card
      className={`shadow-2xl border ${
        error
          ? "border-amber-700/60 bg-slate-900/95"
          : isLoading
          ? "border-slate-700 bg-slate-900/95"
          : isBonaFide
          ? "border-emerald-700/50 bg-slate-900/95"
          : "border-red-700/60 bg-slate-900/95"
      }`}
      data-testid="antispoof-result-card"
    >
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Cpu className="w-4 h-4 text-sky-400" />
            <CardTitle className="text-base font-semibold text-white">
              Anti-Spoofing Analysis — LFCC + LCNN
            </CardTitle>
          </div>
          <Badge variant="cyber" className="text-[10px]">
            Independent Module
          </Badge>
        </div>
        <CardDescription className="text-xs text-slate-400">
          Auxiliary speech authenticity inspection. This output does not approve or reject speaker identity verification.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-5">
        {isLoading && (
          <div className="flex items-center gap-3 p-4 rounded-xl bg-slate-950/70 border border-slate-800 text-xs text-slate-300">
            <Loader2 className="w-4 h-4 animate-spin text-sky-400 flex-shrink-0" />
            <span>Extracting 60-coefficient LFCC features and running LCNN inference...</span>
          </div>
        )}

        {error && !isLoading && (
          <div
            role="alert"
            className="p-4 rounded-xl bg-amber-950/40 border border-amber-800/70 text-amber-200 text-xs flex items-start gap-2.5"
          >
            <AlertCircle className="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5" />
            <div className="space-y-1">
              <p className="font-semibold text-amber-300">Anti-Spoofing Analysis Unavailable</p>
              <p className="text-amber-200/90 leading-relaxed">{error}</p>
            </div>
          </div>
        )}

        {result && !isLoading && (
          <>
            {/* A. Prediction Banner */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 rounded-xl bg-slate-950/80 border border-slate-800">
              <div className="flex items-center gap-3">
                <div
                  className={`w-11 h-11 rounded-full flex items-center justify-center border flex-shrink-0 ${
                    isBonaFide
                      ? "bg-emerald-500/15 border-emerald-500/40 text-emerald-400"
                      : "bg-red-500/15 border-red-500/40 text-red-400"
                  }`}
                >
                  {isBonaFide ? (
                    <ShieldCheck className="w-6 h-6" />
                  ) : (
                    <ShieldAlert className="w-6 h-6" />
                  )}
                </div>
                <div>
                  <span className="text-[11px] uppercase tracking-wider font-mono text-slate-400 block">
                    Predicted Signal Class
                  </span>
                  <span
                    className={`text-xl font-bold tracking-tight ${
                      isBonaFide ? "text-emerald-400" : "text-red-400"
                    }`}
                  >
                    {isBonaFide ? "Bona fide" : "Spoof"}
                  </span>
                </div>
              </div>

              <Badge
                variant={isBonaFide ? "success" : "destructive"}
                className="self-start sm:self-center text-xs px-3 py-1"
              >
                {isBonaFide ? "Class 0 • Bona fide" : "Class 1 • Spoof"}
              </Badge>
            </div>

            {/* B. Raw Model Output Scores */}
            <div className="space-y-3 p-4 rounded-xl bg-slate-950/60 border border-slate-800">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-200">Raw Model Output Scores</span>
                <span className="text-[11px] text-slate-400">
                  Uncalibrated preliminary softmax probabilities
                </span>
              </div>

              {/* Bona fide score */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-slate-300 font-medium">Bona fide probability</span>
                  <span className="font-mono font-semibold text-emerald-400">
                    {formatPercent(result.bonafide_score, 1)}
                  </span>
                </div>
                <div
                  className="h-2 w-full rounded-full bg-slate-800 overflow-hidden"
                  role="progressbar"
                  aria-label="Bona fide probability"
                  aria-valuenow={Math.round(bonafidePct)}
                  aria-valuemin={0}
                  aria-valuemax={100}
                >
                  <div
                    className="h-full rounded-full bg-emerald-500 transition-all duration-300"
                    style={{ width: `${bonafidePct}%` }}
                  />
                </div>
              </div>

              {/* Spoof score */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-slate-300 font-medium">Spoof probability</span>
                  <span className="font-mono font-semibold text-red-400">
                    {formatPercent(result.spoof_score, 1)}
                  </span>
                </div>
                <div
                  className="h-2 w-full rounded-full bg-slate-800 overflow-hidden"
                  role="progressbar"
                  aria-label="Spoof probability"
                  aria-valuenow={Math.round(spoofPct)}
                  aria-valuemin={0}
                  aria-valuemax={100}
                >
                  <div
                    className="h-full rounded-full bg-red-500 transition-all duration-300"
                    style={{ width: `${spoofPct}%` }}
                  />
                </div>
              </div>
            </div>

            {/* C. Processing Information */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 p-4 rounded-xl bg-slate-950/80 border border-slate-800 text-xs">
              <div>
                <span className="text-slate-400 block">Processing Time</span>
                <p className="font-mono font-bold text-blue-400 mt-1">
                  {formatLatency(result.processing_time_ms)}
                </p>
              </div>
              <div>
                <span className="text-slate-400 block">Audio Duration</span>
                <p className="font-mono font-semibold text-slate-200 mt-1">
                  {result.audio_duration_sec.toFixed(2)} s
                </p>
              </div>
              <div>
                <span className="text-slate-400 block">Analysis Status</span>
                <p className="font-semibold text-emerald-400 mt-1">Completed</p>
              </div>
              <div>
                <span className="text-slate-400 block">Model Identifier</span>
                <p
                  className="font-mono text-[11px] font-semibold text-slate-300 mt-1 truncate"
                  title={result.model_identifier}
                >
                  {result.model_identifier}
                </p>
              </div>
            </div>
          </>
        )}

        {/* D. Always-Visible Research Disclaimer */}
        <div
          className="p-3.5 rounded-xl bg-slate-950/90 border border-slate-800 text-[11px] text-slate-300 leading-relaxed flex items-start gap-2.5"
          data-testid="antispoof-disclaimer"
        >
          <AlertTriangle className="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5" />
          <div className="space-y-1">
            <p className="font-semibold text-amber-300">Research & Capability Notice</p>
            <p>{REQUIRED_RESEARCH_DISCLAIMER}</p>
            {result?.scope_notice && (
              <p className="text-slate-400 flex items-center gap-1.5 pt-0.5">
                <Info className="w-3.5 h-3.5 text-sky-400 flex-shrink-0" />
                <span>
                  {result.scope_notice} (Physical replay detection:{" "}
                  {result.replay_detection_supported ? "Supported" : "Not supported"})
                </span>
              </p>
            )}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
