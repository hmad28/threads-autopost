import { Suspense } from "react";
import AccountsPage from "./AccountsClient";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-400">Loading...</p>}>
      <AccountsPage />
    </Suspense>
  );
}
