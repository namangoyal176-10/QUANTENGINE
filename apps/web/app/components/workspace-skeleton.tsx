export function WorkspaceSkeleton() {
  return <div className="stack" role="status" aria-label="Loading workspace">
    <div className="skeleton" style={{ height: 64 }} />
    <div className="skeleton" style={{ height: 180 }} />
  </div>;
}
