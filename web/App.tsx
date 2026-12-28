import { useOauth, useSignInWithGoogle } from "@convex-dev/auth/methods/google/react";
import { useAuthActions } from "@convex-dev/auth/react";
import { useConvexAuth, useMutation, useQuery } from "convex/react";
import { useState } from "react";
import { api } from "../convex/_generated/api";
import { ActivityForm } from "./ActivityForm";
import { Coach } from "./Coach";
import { Consent } from "./Consent";
import { Settings } from "./Settings";
import { ThisWeek } from "./ThisWeek";

function SignIn() {
  const { signIn } = useSignInWithGoogle(api.auth);
  const { flowError } = useOauth();
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);

  async function continueWithGoogle() {
    setFailed(false);
    setPending(true);
    const result = await signIn();
    if (result.status === "error") {
      setFailed(true);
      setPending(false);
    }
  }

  return (
    <>
      <p>Sign in with your invited Google account.</p>
      {(failed || (flowError && !pending)) && (
        <p role="alert">Google sign-in didn’t complete. Please try again.</p>
      )}
      <button type="button" onClick={continueWithGoogle} disabled={pending}>
        Continue with Google
      </button>
    </>
  );
}

function CoachingRecord() {
  const record = useQuery(api.records.current, {});
  const start = useMutation(api.records.start);
  const save = useMutation(api.activities.log);
  const [page, setPage] = useState("Coach");

  if (record === undefined) return <p role="status">Loading your coaching record…</p>;

  return (
    <>
      {record === null ? <Consent start={(timeZone) => {
        setPage("Coach");
        return start({ timeZone });
      }} /> : (
        <>
          <nav aria-label="Coaching record">
            {["Coach", "This week", "Settings"].map((name) => (
              <button key={name} type="button" aria-pressed={page === name} onClick={() => setPage(name)}>
                {name}
              </button>
            ))}
          </nav>
          <div hidden={page !== "Coach"}><Coach recordId={record.recordId} /></div>
          {page === "This week" && <ThisWeek key={record.recordId} {...record} />}
          <div hidden={page !== "This week"}>
            <ActivityForm key={record.recordId} {...record} save={save} />
          </div>
        </>
      )}
      {(!record || page === "Settings") && <Settings record={record} />}
    </>
  );
}

function PilotAccess() {
  const viewer = useQuery(api.pilot.viewer, {});
  const { signOut } = useAuthActions();
  const [signOutFailed, setSignOutFailed] = useState(false);

  if (!viewer) return <p role="status">Checking your invitation…</p>;
  if (viewer.status === "signedOut") return <SignIn />;

  return (
    <>
      {viewer.status === "invitationRequired" ? (
        <>
          <h2>Invitation required</h2>
          <p>Sign out and use the Google account that received your invitation.</p>
        </>
      ) : <CoachingRecord />}
      <button type="button" onClick={async () => {
        setSignOutFailed(false);
        try {
          await signOut();
        } catch {
          setSignOutFailed(true);
        }
      }}>Sign out</button>
      {signOutFailed && <p role="alert">Sign-out didn’t complete. Please try again.</p>}
    </>
  );
}

export default function App() {
  const { isLoading, isAuthenticated } = useConvexAuth();

  return (
    <main>
      <h1>Coach Jack</h1>
      {isLoading ? <p role="status">Checking your session…</p> : (
        isAuthenticated ? <PilotAccess /> : <SignIn />
      )}
    </main>
  );
}
