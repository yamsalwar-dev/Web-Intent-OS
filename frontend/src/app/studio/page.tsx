import { redirect } from "next/navigation";
import { serverApiFetch } from "@/lib/server-api";
import type { AppConfig, AuthUser, Role } from "@/lib/types";
import { StudioWorkspace } from "@/components/studio/studio-workspace";

export const dynamic = "force-dynamic";

export default async function StudioPage() {
  const [config, me] = await Promise.all([
    serverApiFetch<AppConfig>("/api/config"),
    serverApiFetch<{ user: AuthUser | null; role: Role }>("/api/auth/me"),
  ]);

  if (config?.auth_mode === "token_roles" && !me?.user) {
    redirect("/login?next=/studio");
  }

  return (
    <StudioWorkspace
      initialConfig={config}
      initialUser={me?.user ?? null}
    />
  );
}
