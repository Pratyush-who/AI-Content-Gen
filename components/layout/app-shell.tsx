"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  BookOpen,
  CheckSquare,
  Compass,
  Database,
  History,
  LayoutDashboard,
  Menu,
  PenSquare,
  Plug,
  Settings,
  X,
} from "lucide-react";
import { useEchoStore } from "@/lib/store/echo-store";
import { cn } from "@/lib/utils";
import { StatusBanner } from "@/components/ui/state-views";

const PRIMARY_NAV = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/content", label: "Content Studio", icon: PenSquare },
  { href: "/content/queue", label: "Approval Queue", icon: CheckSquare },
  { href: "/content/history", label: "Publish History", icon: History },
  { href: "/research", label: "Research", icon: BookOpen },
  { href: "/trends", label: "Trends", icon: Compass },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
  { href: "/memory", label: "Memory", icon: Database },
  { href: "/integrations", label: "Integrations", icon: Plug },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const sidebarOpen = useEchoStore((s) => s.sidebarOpen);
  const setSidebarOpen = useEchoStore((s) => s.setSidebarOpen);
  const banner = useEchoStore((s) => s.banner);
  const setBanner = useEchoStore((s) => s.setBanner);
  const jobs = useEchoStore((s) => s.jobs);
  const integrations = useEchoStore((s) => s.integrations);
  const drafts = useEchoStore((s) => s.drafts);

  const runningJobs = jobs.filter((j) => j.status === "running" || j.status === "queued").length;
  const pendingCount = drafts.filter((d) => d.status === "pending_review" || d.status === "blocked").length;

  const isActive = (href: string) => {
    if (href === "/content") return pathname === "/content";
    return pathname === href || pathname.startsWith(`${href}/`);
  };

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[#0c0c0f] border-r border-zinc-800/80">
      {/* Brand */}
      <div className="flex h-12 items-center justify-between border-b border-zinc-800/80 px-3.5">
        <Link
          href="/dashboard"
          onClick={() => setSidebarOpen(false)}
          className="flex items-center gap-2.5"
        >
          <span className="flex h-6 w-6 items-center justify-center rounded border border-blue-500/40 bg-blue-500/10 text-blue-400">
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              className="h-3.5 w-3.5"
              aria-hidden="true"
            >
              <path d="M4 12h4l3-7 4 14 3-7h2" />
            </svg>
          </span>
          <div className="leading-none">
            <span className="block text-xs font-semibold tracking-tight text-zinc-100">
              Project Echo
            </span>
            <span className="block text-[10px] font-mono text-zinc-500">
              LOCAL-FIRST X
            </span>
          </div>
        </Link>
        <button
          type="button"
          onClick={() => setSidebarOpen(false)}
          className="rounded p-1 text-zinc-400 hover:bg-zinc-900 hover:text-zinc-100 lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Navigation */}
      <nav aria-label="Main navigation" className="flex-1 space-y-0.5 overflow-y-auto px-2 py-3">
        {PRIMARY_NAV.map((item) => {
          const Icon = item.icon;
          const active = isActive(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setSidebarOpen(false)}
              className={cn(
                "flex items-center justify-between rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
                active
                  ? "bg-zinc-900 text-zinc-100 border border-zinc-800"
                  : "text-zinc-400 hover:bg-zinc-900/50 hover:text-zinc-200 border border-transparent"
              )}
            >
              <span className="flex items-center gap-2.5">
                <Icon className={cn("h-3.5 w-3.5", active ? "text-blue-400" : "text-zinc-500")} />
                <span>{item.label}</span>
              </span>
              {item.href === "/content/queue" && pendingCount > 0 ? (
                <span className="rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-[10px] text-zinc-300 tabular-nums">
                  {pendingCount}
                </span>
              ) : null}
            </Link>
          );
        })}
      </nav>

      {/* Status Footer */}
      <div className="space-y-2 border-t border-zinc-800/80 p-3">
        {/* Connection Status */}
        <div className="rounded-md border border-zinc-800/80 bg-[#111114] px-2.5 py-2">
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-zinc-400">X Connection</span>
            <span className="flex items-center gap-1.5 font-mono text-[10px]">
              <span
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  integrations.x.connected ? "bg-emerald-400" : "bg-amber-400"
                )}
              />
              <span className={integrations.x.connected ? "text-emerald-300" : "text-amber-300"}>
                {integrations.x.connected ? "CONNECTED" : "MOCK MODE"}
              </span>
            </span>
          </div>
          <div className="mt-1.5 flex items-center justify-between text-[11px]">
            <span className="text-zinc-400">Background Jobs</span>
            <span className="flex items-center gap-1 font-mono text-[10px] text-zinc-300 tabular-nums">
              <Activity
                className={cn(
                  "h-3 w-3",
                  runningJobs > 0 ? "text-blue-400" : "text-zinc-500"
                )}
              />
              {runningJobs > 0 ? `${runningJobs} running` : "idle"}
            </span>
          </div>
        </div>

        {/* Settings link */}
        <Link
          href="/settings"
          onClick={() => setSidebarOpen(false)}
          className={cn(
            "flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
            isActive("/settings")
              ? "bg-zinc-900 text-zinc-100 border border-zinc-800"
              : "text-zinc-400 hover:bg-zinc-900/50 hover:text-zinc-200 border border-transparent"
          )}
        >
          <Settings className={cn("h-3.5 w-3.5", isActive("/settings") ? "text-blue-400" : "text-zinc-500")} />
          <span>Settings</span>
        </Link>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#09090b] text-zinc-100">
      {/* Desktop Sidebar */}
      <aside className="hidden w-60 shrink-0 lg:sticky lg:top-0 lg:block lg:h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {sidebarOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/70"
            onClick={() => setSidebarOpen(false)}
            aria-hidden="true"
          />
          <div className="relative z-10 w-64 max-w-[80vw]">{sidebarContent}</div>
        </div>
      ) : null}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile Top Bar */}
        <header className="sticky top-0 z-30 flex h-12 items-center justify-between border-b border-zinc-800/80 bg-[#0c0c0f]/95 px-4 backdrop-blur lg:hidden">
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            className="rounded-md border border-zinc-800 bg-zinc-900 p-1.5 text-zinc-300"
            aria-label="Open navigation"
          >
            <Menu className="h-4 w-4" />
          </button>
          <span className="text-xs font-semibold text-zinc-100">Project Echo</span>
          <span className="font-mono text-[10px] text-zinc-500">
            {runningJobs > 0 ? `${runningJobs} job` : "idle"}
          </span>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-5 sm:px-6 lg:px-8">
          {banner ? (
            <div className="mb-4">
              <StatusBanner
                tone={banner.tone}
                message={banner.message}
                onDismiss={() => setBanner(null)}
              />
            </div>
          ) : null}
          {children}
        </main>
      </div>
    </div>
  );
}
