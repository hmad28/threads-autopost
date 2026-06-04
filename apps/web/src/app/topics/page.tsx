import { Suspense } from "react";
import TopicsPage from "./TopicsClient";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-400">Loading...</p>}>
      <TopicsPage />
    </Suspense>
  );
}
