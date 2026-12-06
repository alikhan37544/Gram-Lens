export function SplashSkeleton() {
  return (
    <div className="appShell" aria-busy="true" aria-label="Loading GramLens">
      <div className="appMain">
        <div className="skeleton skeletonLine" style={{ width: 128, height: 18 }} />
        <div
          className="skeleton skeletonLine"
          style={{ width: 220, height: 38, marginTop: 14 }}
        />
        <div
          className="skeleton skeletonCircle"
          style={{ width: 190, height: 190, margin: "30px auto 24px" }}
        />
        <div className="skeleton skeletonCard" style={{ marginBottom: 12 }} />
        <div className="skeleton skeletonCard" />
      </div>
    </div>
  );
}

export function MealListSkeleton({ count = 3 }: { count?: number }) {
  return (
    <div className="stack" aria-hidden="true">
      {Array.from({ length: count }).map((_, index) => (
        <div
          key={index}
          className="skeleton skeletonCard"
          style={{ height: 92, animationDelay: `${index * 90}ms` }}
        />
      ))}
    </div>
  );
}

export function DetailSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading meal">
      <div className="skeleton skeletonLine" style={{ width: 110, height: 16 }} />
      <div
        className="skeleton skeletonLine"
        style={{ width: 250, height: 34, marginTop: 12 }}
      />
      <div
        className="skeleton skeletonCard"
        style={{ height: 150, marginTop: 22 }}
      />
      <div className="skeleton skeletonCard" style={{ height: 220, marginTop: 16 }} />
      <div className="skeleton skeletonCard" style={{ height: 160, marginTop: 16 }} />
    </div>
  );
}
