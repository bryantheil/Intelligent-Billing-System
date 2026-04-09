import type { StickySidebarShellProps } from "../../types";

export function StickySidebarShell({ children }: StickySidebarShellProps) {
  return (
    <aside className="min-w-0 space-y-6 self-start xl:sticky xl:top-24">
      {children}
    </aside>
  );
}
