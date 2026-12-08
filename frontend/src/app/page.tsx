import { serverApiFetch } from "@/lib/server-api";
import type { AuthUser, Role } from "@/lib/types";
import { LandingView } from "@/components/landing/landing-view";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const [meRes, actionsRes, runsRes] = await Promise.all([
    serverApiFetch<{ user: AuthUser | null; role: Role }>("/api/auth/me"),
    serverApiFetch<{ actions: Array<unknown> }>("/api/actions"),
    serverApiFetch<{ runs: Array<unknown> }>("/api/runs"),
  ]);

  return (
    <LandingView
      initialUser={meRes?.user ?? null}
      initialActionsCount={actionsRes?.actions?.length ?? 18}
      initialRunsCount={runsRes?.runs?.length ?? 0}
    />
  );
}
