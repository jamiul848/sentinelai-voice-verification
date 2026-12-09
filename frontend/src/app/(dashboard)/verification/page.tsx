"use client";

import React, { useRef, useState } from "react";
import Link from "next/link";
import { useDemoStore } from "@/store/useDemoStore";
import { AudioRecorder } from "@/components/voice/AudioRecorder";
import { AntiSpoofResult } from "@/components/antispoof/AntiSpoofResult";
import { CombinedVerificationResult } from "@/components/biometrics/CombinedVerificationResult";
import {
  useConsentStatus,
  useVerifyCombined,
  useVerifyVoice,
  useVoiceProfile,
} from "@/hooks/useBiometrics";
import {
  resolveAntiSpoofAvailability,
  useAntiSpoofCheck,
  useAntiSpoofHealth,
} from "@/hooks/useAntiSpoof";
import { validateAntiSpoofAudioFile } from "@/services/antispoof.service";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { formatDateTime, formatLatency, formatScore } from "@/lib/utils";
import {
  AntiSpoofCheckResponse,
  CombinedVerificationResponse,
  VerificationResponse,
} from "@/types";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Cpu,
  FileCheck,
  FileUp,
  Mic,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

export default function VerificationPage() {
  const isDemoMode = useDemoStore((s) => s.isDemoMode);
  const { data: profile, isLoading: isProfileLoading } = useVoiceProfile();
  const { data: consent, isLoading: isConsentLoading } = useConsentStatus();
  const verifyMutation = useVerifyVoice();
  const combinedMutation = useVerifyCombined();

  const antiSpoofHealthQuery = useAntiSpoofHealth();
  const antiSpoofMutation = useAntiSpoofCheck();

  const [probeFile, setProbeFile] = useState<File | null>(null);
  const [result, setResult] = useState<VerificationResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [combinedResult, setCombinedResult] = useState<CombinedVerificationResponse | null>(null);
  const [combinedError, setCombinedError] = useState<string | null>(null);

  const [antiSpoofResult, setAntiSpoofResult] = useState<AntiSpoofCheckResponse | null>(null);
  const [antiSpoofError, setAntiSpoofError] = useState<string | null>(null);

  const verifyInFlightRef = useRef(false);
  const combinedInFlightRef = useRef(false);
  const antiSpoofInFlightRef = useRef(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const availability = resolveAntiSpoofAvailability(
    antiSpoofHealthQuery.data,
    antiSpoofHealthQuery.isLoading,
    antiSpoofHealthQuery.isError
  );

  const handleProbeRecorded = (file: File) => {
    setProbeFile(file);
    setResult(null);
    setErrorMsg(null);
    setCombinedResult(null);
    setCombinedError(null);
    setAntiSpoofResult(null);
    setAntiSpoofError(null);
  };

  const handleProbeReset = () => {
    setProbeFile(null);
    setResult(null);
    setErrorMsg(null);
    setCombinedResult(null);
    setCombinedError(null);
    setAntiSpoofResult(null);
    setAntiSpoofError(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const handleFileUploadChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const selected = e.target.files?.[0];
    if (!selected) return;

    const validationError = validateAntiSpoofAudioFile(selected);
    if (validationError) {
      setAntiSpoofError(validationError);
      setAntiSpoofResult(null);
      e.target.value = "";
      return;
    }

    handleProbeRecorded(selected);
  };

  const runAntiSpoofCheck = async (targetFile: File) => {
    if (antiSpoofInFlightRef.current || antiSpoofMutation.isPending) {
      return;
    }

    const validationError = validateAntiSpoofAudioFile(targetFile);
    if (validationError) {
      setAntiSpoofError(validationError);
      setAntiSpoofResult(null);
      return;
    }

    antiSpoofInFlightRef.current = true;
    setAntiSpoofError(null);
    setAntiSpoofResult(null);

    try {
      const response = await antiSpoofMutation.mutateAsync(targetFile);
      setAntiSpoofResult(response);
    } catch (err: any) {
      setAntiSpoofError(
        err?.message || "Anti-spoofing analysis could not be completed. Please try again."
      );
    } finally {
      antiSpoofInFlightRef.current = false;
    }
  };

  const handleExecuteVerification = async () => {
    if (!probeFile) {
      setErrorMsg("Please record or upload a voice sample before initiating verification.");
      return;
    }
    if (verifyInFlightRef.current || verifyMutation.isPending) {
      return;
    }

    verifyInFlightRef.current = true;
    setErrorMsg(null);
    setResult(null);
    setCombinedError(null);
    setCombinedResult(null);

    // Run independent Anti-Spoofing Analysis — LFCC + LCNN in parallel on the same audio file.
    // Anti-spoof outcomes and failures remain isolated and never alter ECAPA verification decisions.
    const antiSpoofPromise = runAntiSpoofCheck(probeFile);

    try {
      const response = await verifyMutation.mutateAsync({ file: probeFile });
      setResult(response);
    } catch (err: any) {
      setErrorMsg(
        err.message ||
          "Verification service failed. Confirm your voice profile is active and audio quality is adequate."
      );
    } finally {
      verifyInFlightRef.current = false;
    }

    await antiSpoofPromise;
  };

  const handleStandaloneAntiSpoof = async () => {
    if (!probeFile) {
      setAntiSpoofError("Please record or upload a WAV or FLAC audio file first.");
      return;
    }
    await runAntiSpoofCheck(probeFile);
  };

  const handleCombinedVerification = async () => {
    if (!probeFile) {
      setCombinedError("Please record or upload a voice sample before initiating combined verification.");
      return;
    }
    if (
      combinedInFlightRef.current ||
      combinedMutation.isPending ||
      verifyInFlightRef.current ||
      verifyMutation.isPending
    ) {
      return;
    }

    const validationError = validateAntiSpoofAudioFile(probeFile);
    if (validationError) {
      setCombinedError(validationError);
      setCombinedResult(null);
      return;
    }

    combinedInFlightRef.current = true;
    setCombinedError(null);
    setCombinedResult(null);
    setErrorMsg(null);
    setResult(null);
    setAntiSpoofError(null);
    setAntiSpoofResult(null);

    try {
      const response = await combinedMutation.mutateAsync({ file: probeFile });
      setCombinedResult(response);
    } catch (err: any) {
      setCombinedError(
        err?.message ||
          "Combined voice authentication could not be completed. Please try again."
      );
    } finally {
      combinedInFlightRef.current = false;
    }
  };

  const resetFlow = () => {
    handleProbeReset();
  };

  const isCheckingPrerequisites = isProfileLoading || isConsentLoading;
  const hasActiveConsent = consent?.has_active_consent ?? false;
  const isProfileActive = profile?.status === "ACTIVE";

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      {/* Header + Independent Module Health Status */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold text-white tracking-tight">Voice Verification</h1>
            {isDemoMode && (
              <Badge variant="warning" className="gap-1 text-[10px]">
                <Sparkles className="w-3 h-3" /> DEMO
              </Badge>
            )}
          </div>
          <p className="text-xs sm:text-sm text-slate-400">
            Record or upload a voice sample for Speaker Verification (ECAPA-TDNN) and independent Anti-Spoofing Analysis (LFCC + LCNN).
          </p>
        </div>

        <div className="flex items-center gap-2 self-start sm:self-center">
          <Badge
            variant={
              availability === "available"
                ? "success"
                : availability === "checking"
                ? "secondary"
                : "warning"
            }
            className="gap-1.5 text-[11px] py-1 px-2.5"
            data-testid="antispoof-health-badge"
          >
            <Cpu className="w-3 h-3" />
            <span>
              Anti-Spoofing:{" "}
              {availability === "available"
                ? "Available"
                : availability === "checking"
                ? "Checking"
                : "Unavailable"}
            </span>
          </Badge>
        </div>
      </div>

      {errorMsg && (
        <div className="p-4 rounded-xl bg-red-950/60 border border-red-800 text-red-300 text-xs flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <AlertCircle className="w-4 h-4 flex-shrink-0" />
            <span>{errorMsg}</span>
          </div>
          <Button size="sm" variant="outline" onClick={resetFlow} className="text-xs">
            Dismiss
          </Button>
        </div>
      )}

      {combinedError && (
        <div
          role="alert"
          className="p-4 rounded-xl bg-red-950/60 border border-red-800 text-red-300 text-xs flex items-center justify-between"
        >
          <div className="flex items-center gap-2.5">
            <AlertCircle className="w-4 h-4 flex-shrink-0" />
            <span>{combinedError}</span>
          </div>
          <Button size="sm" variant="outline" onClick={resetFlow} className="text-xs">
            Dismiss
          </Button>
        </div>
      )}

      {/* Prerequisite Check: Missing Profile */}
      {!isCheckingPrerequisites && !isProfileActive && !isDemoMode && (
        <Card className="border-amber-800/60 bg-slate-900/90 shadow-2xl">
          <CardHeader>
            <div className="w-10 h-10 rounded-xl bg-amber-500/20 border border-amber-500/40 flex items-center justify-center text-amber-400 mb-2">
              <ShieldAlert className="w-5 h-5" />
            </div>
            <CardTitle className="text-lg font-bold text-white">Active Voice Profile Required</CardTitle>
            <CardDescription className="text-xs text-slate-400">
              Identity verification performs a 1:1 biometric comparison against a registered reference voiceprint.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <p className="text-xs text-slate-300 leading-relaxed">
              {profile?.status === "REVOKED"
                ? "Your voice profile has been revoked and its biometric vector shredded. Verification is blocked until you re-enroll."
                : "No active voice profile was found for your account. Please complete enrollment by providing three reference speech samples."}
            </p>
            <div className="pt-2">
              <Link href="/enrollment">
                <Button className="bg-blue-600 hover:bg-blue-500 text-white gap-2 text-xs font-semibold px-6">
                  <Mic className="w-4 h-4" />
                  <span>{profile?.status === "REVOKED" ? "Re-enroll Voice" : "Begin Voice Enrollment"}</span>
                </Button>
              </Link>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Prerequisite Check: Missing Consent */}
      {!isCheckingPrerequisites && isProfileActive && !hasActiveConsent && !isDemoMode && (
        <Card className="border-blue-800/60 bg-slate-900/90 shadow-2xl">
          <CardHeader>
            <div className="w-10 h-10 rounded-xl bg-blue-500/20 border border-blue-500/40 flex items-center justify-center text-blue-400 mb-2">
              <FileCheck className="w-5 h-5" />
            </div>
            <CardTitle className="text-lg font-bold text-white">Biometric Consent Needed</CardTitle>
            <CardDescription className="text-xs text-slate-400">
              Under GDPR and BIPA requirements, active legal authorization is required before processing acoustic biometric vectors.
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-2">
            <Link href="/enrollment">
              <Button className="bg-blue-600 hover:bg-blue-500 text-white gap-2 text-xs font-semibold px-6">
                <span>Review & Authorize Consent</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </Button>
            </Link>
          </CardContent>
        </Card>
      )}

      {/* Standalone File-Upload Anti-Spoof Panel when ECAPA enrollment/consent is pending */}
      {!isCheckingPrerequisites && (!isProfileActive || !hasActiveConsent) && !isDemoMode && (
        <Card className="border-slate-800 bg-slate-900/90 shadow-xl">
          <CardHeader>
            <CardTitle className="text-base font-semibold text-white">
              Anti-Spoofing Analysis — LFCC + LCNN (Standalone Upload)
            </CardTitle>
            <CardDescription className="text-xs text-slate-400">
              You can upload a WAV or FLAC recording to run independent anti-spoofing analysis while voice enrollment is pending.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".wav,.flac,audio/wav,audio/flac"
                  onChange={handleFileUploadChange}
                  className="hidden"
                  aria-label="Upload WAV or FLAC audio file"
                />
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => fileInputRef.current?.click()}
                  className="text-xs gap-2"
                >
                  <FileUp className="w-3.5 h-3.5" />
                  <span>Select WAV / FLAC File</span>
                </Button>
                {probeFile && (
                  <span className="text-xs text-emerald-400 font-medium truncate max-w-[200px]">
                    {probeFile.name}
                  </span>
                )}
              </div>

              <Button
                type="button"
                variant="secondary"
                onClick={handleStandaloneAntiSpoof}
                disabled={!probeFile || antiSpoofMutation.isPending}
                isLoading={antiSpoofMutation.isPending}
                className="text-xs gap-2"
              >
                <Cpu className="w-4 h-4" />
                <span>Analyze Anti-Spoof</span>
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Recording & Upload Stage (Permitted when profile is active and consent granted, or demo mode) */}
      {(isProfileActive || isDemoMode) && (hasActiveConsent || isDemoMode) && !result && !combinedResult && (
        <Card className="border-slate-800 bg-slate-900/90 shadow-2xl">
          <CardHeader>
            <CardTitle className="text-base font-semibold text-white">Live Voice Probe</CardTitle>
            <CardDescription className="text-xs text-slate-400">
              Speak clearly into your microphone for at least 1 second or upload an existing WAV/FLAC recording. Probes are evaluated in memory and never stored permanently.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <AudioRecorder
              sampleLabel="Verification Probe Utterance"
              minDurationSec={1.0}
              maxDurationSec={60.0}
              onRecordingComplete={handleProbeRecorded}
              onRecordingReset={handleProbeReset}
            />

            {/* Optional existing WAV/FLAC upload reusing the exact same probe state */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-slate-800/80 bg-slate-950/50 px-4 py-3">
              <span className="text-xs text-slate-400">
                Or upload an existing WAV / FLAC recording:
              </span>
              <div className="flex items-center gap-2">
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".wav,.flac,audio/wav,audio/flac"
                  onChange={handleFileUploadChange}
                  className="hidden"
                  aria-label="Upload existing WAV or FLAC audio file"
                />
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => fileInputRef.current?.click()}
                  className="text-xs gap-1.5"
                >
                  <FileUp className="w-3.5 h-3.5" />
                  <span>Upload WAV / FLAC</span>
                </Button>
              </div>
            </div>

            <div className="flex flex-col sm:flex-row items-center justify-between gap-4 pt-2">
              <div className="text-xs text-slate-400">
                {probeFile ? (
                  <span className="text-emerald-400 font-medium flex items-center gap-1.5">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Probe captured ({probeFile.name})
                  </span>
                ) : (
                  <span>Awaiting microphone capture...</span>
                )}
              </div>

              <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5 w-full sm:w-auto flex-wrap justify-end">
                <Button
                  type="button"
                  variant="outline"
                  onClick={handleStandaloneAntiSpoof}
                  disabled={
                    !probeFile ||
                    antiSpoofMutation.isPending ||
                    verifyMutation.isPending ||
                    combinedMutation.isPending
                  }
                  isLoading={antiSpoofMutation.isPending && !verifyMutation.isPending}
                  className="gap-2 text-xs font-semibold px-4"
                >
                  <Cpu className="w-4 h-4" />
                  <span>Analyze Anti-Spoof</span>
                </Button>

                <Button
                  type="button"
                  variant="outline"
                  onClick={handleExecuteVerification}
                  disabled={!probeFile || verifyMutation.isPending || combinedMutation.isPending}
                  isLoading={verifyMutation.isPending}
                  className="gap-2 text-xs font-semibold px-4 border-blue-600/40 text-blue-400 hover:bg-blue-950/40"
                >
                  <ShieldCheck className="w-4 h-4" />
                  <span>Verify Voiceprint</span>
                </Button>

                <Button
                  type="button"
                  onClick={handleCombinedVerification}
                  disabled={
                    !probeFile ||
                    combinedMutation.isPending ||
                    verifyMutation.isPending ||
                    antiSpoofMutation.isPending
                  }
                  isLoading={combinedMutation.isPending}
                  className="bg-blue-600 hover:bg-blue-500 text-white gap-2 text-xs font-semibold px-5 shadow-sm"
                >
                  <ShieldCheck className="w-4 h-4" />
                  <span>Verify Identity + Detect Spoof</span>
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* ECAPA Speaker Verification Decision Result Card */}
      {result && (
        <div className="space-y-6 animate-in fade-in zoom-in-95 duration-200">
          <Card
            className={`shadow-2xl border ${
              result.decision === "MATCH"
                ? "border-emerald-600/60 bg-slate-900/95"
                : "border-red-600/60 bg-slate-900/95"
            }`}
          >
            <CardContent className="p-8 space-y-6 text-center">
              {/* Decision Badge & Icon */}
              <div
                className={`w-20 h-20 rounded-full flex items-center justify-center mx-auto border ${
                  result.decision === "MATCH"
                    ? "bg-emerald-500/20 border-emerald-500/50 text-emerald-400 glow-success"
                    : "bg-red-500/20 border-red-500/50 text-red-400 glow-danger"
                }`}
              >
                {result.decision === "MATCH" ? (
                  <ShieldCheck className="w-10 h-10" />
                ) : (
                  <ShieldAlert className="w-10 h-10" />
                )}
              </div>

              <div className="space-y-1">
                <span className="text-xs uppercase font-mono tracking-widest text-slate-400">
                  Speaker Verification — ECAPA-TDNN • Acoustic Assessment Result
                </span>
                <h2
                  className={`text-3xl font-extrabold tracking-tight ${
                    result.decision === "MATCH" ? "text-emerald-400" : "text-red-400"
                  }`}
                >
                  {result.decision === "MATCH" ? "AUTHENTIC MATCH" : "NO MATCH / IMPOSTOR REJECTED"}
                </h2>
                <p className="text-xs text-slate-400 max-w-md mx-auto pt-1">
                  {result.decision === "MATCH"
                    ? "Claimant voice embedding meets calibrated similarity criteria against the enrolled reference profile."
                    : "Observed cosine similarity score fell below the active operating threshold. Identity could not be verified."}
                </p>
              </div>

              {/* Score & Threshold Metrics Grid */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 max-w-2xl mx-auto p-4 rounded-xl bg-slate-950/80 border border-slate-800 text-left text-xs">
                <div>
                  <span className="text-slate-400">Observed Similarity</span>
                  <p
                    className={`font-mono text-base font-bold mt-1 ${
                      result.decision === "MATCH" ? "text-emerald-400" : "text-red-400"
                    }`}
                  >
                    {formatScore(result.similarity_score)}
                  </p>
                </div>

                <div>
                  <span className="text-slate-400">Operating Threshold</span>
                  <p className="font-mono text-base font-bold text-slate-200 mt-1">
                    {formatScore(result.applied_threshold)}
                  </p>
                </div>

                <div>
                  <span className="text-slate-400">Evaluation Latency</span>
                  <p className="font-mono text-base font-bold text-blue-400 mt-1">
                    {formatLatency(result.processing_time_ms)}
                  </p>
                </div>

                <div>
                  <span className="text-slate-400">Threshold Version</span>
                  <p className="font-mono text-xs font-semibold text-slate-300 mt-2 truncate">
                    {result.threshold_version || "Default"}
                  </p>
                </div>
              </div>

              {/* Audit Event Reference */}
              <div className="text-[11px] text-slate-500 font-mono">
                Transaction ID: {result.verification_id} • Executed: {formatDateTime(result.timestamp)}
              </div>

              {/* Action Buttons */}
              <div className="flex flex-col sm:flex-row items-center justify-center gap-3 pt-2">
                <Button onClick={resetFlow} variant="secondary" className="gap-2 text-xs w-full sm:w-auto">
                  <RotateCcw className="w-3.5 h-3.5" />
                  <span>Verify Again</span>
                </Button>
                <Link href="/history" className="w-full sm:w-auto">
                  <Button variant="outline" className="text-xs w-full sm:w-auto gap-1.5">
                    <span>View Audit Logs</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </Button>
                </Link>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Combined Server-Side Speaker Verification + Anti-Spoofing Decision */}
      {combinedResult && (
        <CombinedVerificationResult
          result={combinedResult}
          onReset={resetFlow}
        />
      )}

      {/* Separate Anti-Spoofing Analysis Result Module */}
      <AntiSpoofResult
        result={antiSpoofResult}
        isLoading={antiSpoofMutation.isPending}
        error={antiSpoofError}
      />
    </div>
  );
}
