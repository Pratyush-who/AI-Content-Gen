"use client";

import { AlertCircle, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Panel } from "@/components/ui/card";

export default function GlobalErrorBoundary({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="flex min-h-[60vh] items-center justify-center p-4">
      <Panel className="max-w-md border-red-900/60 bg-red-950/20 p-5">
        <div className="flex items-start gap-2.5 text-red-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
          <div className="space-y-1.5">
            <h2 className="text-sm font-medium">Something went wrong</h2>
            <p className="text-xs text-red-300/90">
              {error.message || "An unexpected error occurred in Project Echo."}
            </p>
            <div className="pt-2">
              <Button size="sm" variant="secondary" onClick={reset}>
                <RotateCcw className="h-3.5 w-3.5" />
                Try again
              </Button>
            </div>
          </div>
        </div>
      </Panel>
    </div>
  );
}
