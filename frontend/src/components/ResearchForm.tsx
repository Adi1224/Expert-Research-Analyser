"use client";

import { useState, type FormEvent } from "react";
import type { ResearchDepth, ResearchRequest } from "@/lib/types";

interface Props {
  onSubmit: (request: ResearchRequest) => Promise<void>;
}

const DEPTHS: { value: ResearchDepth; label: string }[] = [
  { value: "quick", label: "Quick" },
  { value: "standard", label: "Standard" },
  { value: "deep", label: "Deep" },
];

export function ResearchForm({ onSubmit }: Props) {
  const [topic, setTopic] = useState("");
  const [depth, setDepth] = useState<ResearchDepth>("standard");
  const [submitting, setSubmitting] = useState(false);

  const trimmed = topic.trim();
  const canSubmit = trimmed.length >= 3 && !submitting;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canSubmit) return;
    setSubmitting(true);
    try {
      await onSubmit({ topic: trimmed, depth });
      setTopic("");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-3 sm:flex-row sm:items-end">
      <label className="flex flex-1 flex-col gap-1 text-sm font-medium">
        Research topic
        <input
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          placeholder="e.g. Recent advances in solid-state batteries"
          maxLength={500}
          className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-base font-normal dark:border-zinc-700 dark:bg-zinc-900"
        />
      </label>
      <label className="flex flex-col gap-1 text-sm font-medium">
        Depth
        <select
          value={depth}
          onChange={(e) => setDepth(e.target.value as ResearchDepth)}
          className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-base font-normal dark:border-zinc-700 dark:bg-zinc-900"
        >
          {DEPTHS.map((d) => (
            <option key={d.value} value={d.value}>
              {d.label}
            </option>
          ))}
        </select>
      </label>
      <button
        type="submit"
        disabled={!canSubmit}
        className="rounded-md bg-indigo-600 px-4 py-2 font-medium text-white hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {submitting ? "Analysing…" : "Analyse"}
      </button>
    </form>
  );
}
