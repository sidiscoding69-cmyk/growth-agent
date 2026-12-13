import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatUsd(n: number | null | undefined) {
  return `$${(n ?? 0).toFixed(3)}`;
}

export function formatWhen(iso: string | null | undefined) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

export function errorMessage(e: unknown): string {
  if (e && typeof e === "object" && "detail" in e) {
    const d = (e as { detail: unknown }).detail;
    const inner = d && typeof d === "object" && "detail" in d ? (d as { detail: unknown }).detail : d;
    if (typeof inner === "string") return inner;
    if (Array.isArray(inner)) return inner.map((x) => (typeof x === "string" ? x : JSON.stringify(x))).join("; ");
  }
  return e instanceof Error ? e.message : "Unexpected error";
}

export function splitList(text: string): string[] {
  return text
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

export const PLATFORMS = ["reddit", "youtube", "instagram", "x", "linkedin", "web"] as const;
