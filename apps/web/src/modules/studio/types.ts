import type { VideoListItem } from "@/modules/videos/types";

export type VoiceStatus = {
  voices: { key: string; label: string; description: string }[];
  unavailable_reason: string | null;
};

export type StudioStyle = {
  key: string;
  label: string;
  description: string;
  template: string;
  needs: "situation" | "compare" | "clip" | "evidence" | null;
  estimates: Record<string, number>;
  silent_estimates: Record<string, number>;
  unavailable_reason: string | null;
};

export type StudioAnalysis = {
  suggested_name: string;
  features: number;
  images: number;
  clips: number;
  missing: string[];
  styles: StudioStyle[];
  durations: number[];
  voice: VoiceStatus;
  capabilities: { kind: string; label: string; unavailable_reason: string | null }[];
};

export type StudioCreated = { videos: VideoListItem[]; seconds: number[] };
