"use client";

export function ApiBanner({ error }: { error: string }) {
  return (
    <div className="mb-6 rounded-2xl border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
      <div className="font-medium">API unreachable</div>
      <div className="mt-1 text-danger/90">
        {error}. Start the FastAPI server on <code className="font-mono">127.0.0.1:8787</code>.
      </div>
    </div>
  );
}
