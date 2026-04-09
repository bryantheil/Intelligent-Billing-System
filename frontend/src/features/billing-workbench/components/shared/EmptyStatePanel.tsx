interface EmptyStatePanelProps {
  title: string;
  description: string;
}

export function EmptyStatePanel({ title, description }: EmptyStatePanelProps) {
  return (
    <div className="rounded-2xl border border-dashed border-slate-300 bg-slate-50 px-6 py-10 text-center">
      <p className="text-sm font-medium text-slate-800">{title}</p>
      <p className="mt-2 text-sm text-slate-500">{description}</p>
    </div>
  );
}
