import { useEffect, useRef, useState } from "react";
import { confirmContact, lookupContact } from "../../../shared/api/assistant";
import type { ProductRecord } from "../../../shared/types/product";

export function VendorContactLink({ product }: { product: ProductRecord }) {
  const { product_id: id, name } = product.identity;
  const [pending, setPending] = useState<{ url: string; token: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (pending) dialog.current?.showModal();
    else dialog.current?.close();
  }, [pending]);

  async function openContact() {
    setMessage("");
    // Open synchronously so the browser associates this tab with the user's click.
    const tab = window.open("about:blank", "_blank");
    if (!tab) {
      setMessage("Allow pop-ups to open the contact page.");
      return;
    }
    tab.opener = null;
    tab.document.title = "Finding contact page…";
    tab.document.body.textContent = "Finding the contact page for " + name + "…";
    setBusy(true);
    try {
      const { url, token } = await lookupContact(id);
      const destination = new URL(url);
      if (destination.protocol !== "https:" || destination.hostname.split(".").includes("capterra"))
        throw new Error("No contact page found.");
      if (tab.closed) return;
      tab.location.replace(destination.href);
      if (token) setPending({ url, token });
    } catch (error) {
      tab.close();
      setMessage(error instanceof Error ? error.message : "Contact search unavailable.");
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    if (!pending) return;
    setBusy(true);
    try {
      await confirmContact(id, pending.token);
      setMessage("Contact page saved.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not save this page.");
    } finally {
      setBusy(false);
      setPending(null);
    }
  }

  return <div className="vendor-contact">
    <button type="button" className="primary-button" onClick={openContact} disabled={busy}>
      {busy ? pending ? "Saving…" : "Finding contact…" : "Contact"}
    </button>
    {message && <small role="status">{message}</small>}
    <dialog ref={dialog} className="contact-confirm" aria-label="Confirm contact page"
      onCancel={() => setPending(null)}>
      <strong>Is this the correct contact page for {name}?</strong>
      <p>{pending?.url}</p>
      <footer>
        <button type="button" className="text-button" disabled={busy} onClick={() => setPending(null)}>No</button>
        <button type="button" className="primary-button" disabled={busy} onClick={save}>Yes, save</button>
      </footer>
    </dialog>
  </div>;
}
