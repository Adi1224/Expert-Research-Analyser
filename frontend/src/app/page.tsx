import { Dashboard } from "@/components/Dashboard";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 px-4 py-10 sm:px-8">
      <header>
        <h1 className="text-3xl font-semibold tracking-tight">Expert Research Analyser</h1>
        <p className="mt-1 text-zinc-500">
          Analyse a topic, review key findings and check every claim against its sources.
        </p>
      </header>
      <Dashboard />
    </main>
  );
}
