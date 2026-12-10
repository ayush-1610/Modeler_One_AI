// A person signed in through Keycloak whose account has no Modeler One role yet (proxy.ts sends them here): one page
// that says so and what to ask for, instead of every page answering "forbidden".

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { AuthPage } from "@/components/auth/AuthPage";
import { ROLES } from "@/lib/help-sections";
import { ACCESS_ROLES, COOKIE, oidcConfig, realmRoles } from "@/lib/oidc";
import { signedInName } from "@/lib/session";

// The roles a person asks for here (the administrator's role is the platform owner's, given only in Keycloak's console).
const ASK_FOR = ["modeler-viewer", "modeler-curator", "modeler-reviewer", "modeler-qa"] as const;

export const metadata = { title: "No access yet · Modeler One" };

export default async function NoAccess() {
  if (!oidcConfig()) redirect("/");                       // the DEV sign-in has every role
  const name = await signedInName();
  // proxy.ts sends here only a person with none of ACCESS_ROLES; one who has since been given a role is told so
  const opened = realmRoles((await cookies()).get(COOKIE.access)?.value)
    .some((r) => (ACCESS_ROLES as readonly string[]).includes(r));
  return (
    <AuthPage title="Your account has no access yet" lede="You are signed in; your administrator opens Modeler One to you." testId="no-access-page">
      {opened ? (
        <p data-testid="no-access-opened">
          You are signed in{name ? <> as <strong>{name}</strong></> : null}, and your account now has a Modeler One role:
          try again to open it.
        </p>
      ) : (
        <>
          <p>
            You are signed in{name ? <> as <strong>{name}</strong></> : null}, but your account has no Modeler One role.
          </p>
          <p>Ask your administrator to give you one in Admin → People:</p>
          <ul className="auth-notes" data-testid="no-access-roles">
            {ASK_FOR.map((r) => <li key={r}><strong>{ROLES[r]!.name}</strong>: {ROLES[r]!.can}.</li>)}
          </ul>
        </>
      )}
      <div className="auth-acts">
        <a className="btn primary" href="/" data-testid="no-access-again">Try again</a>
        <a className="btn" href="/auth/logout" data-testid="no-access-sign-out">Sign out</a>
      </div>
    </AuthPage>
  );
}
