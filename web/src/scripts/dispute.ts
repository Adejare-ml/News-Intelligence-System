/**
 * The dispute form (/dispute/): fills in the record from ?ref= (the
 * "Dispute this record" links) and posts the form as JSON to /api/dispute.
 * Without JavaScript the browser posts the form itself and gets a page back.
 */
document.querySelectorAll<HTMLFormElement>("form[data-dispute]").forEach((form) => {
  const status = form.querySelector<HTMLElement>("[data-dispute-status]");
  const count = form.querySelector<HTMLElement>("[data-dispute-count]");
  const say = (msg: string, kind: "ok" | "error" | "" = "") => {
    if (!status) return;
    status.textContent = msg;
    status.classList.toggle("ok", kind === "ok");
    status.classList.toggle("error", kind === "error");
  };
  const field = (name: string) => form.elements.namedItem(name) as HTMLInputElement | HTMLTextAreaElement | null;

  const ref = new URLSearchParams(location.search).get("ref");
  const refInput = field("ref");
  if (ref && refInput && !refInput.value) refInput.value = ref.slice(0, 200);

  const msgInput = field("message");
  const syncCount = () => {
    if (!count || !msgInput) return;
    count.textContent = `${msgInput.value.length.toLocaleString("en-GB")} / 4,000 characters.`;
  };
  syncCount();
  msgInput?.addEventListener("input", syncCount);

  form.addEventListener("input", () => {
    if (status?.classList.contains("error")) say("");
  });
  form.addEventListener("change", () => {
    if (status?.classList.contains("error")) say("");
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (form.classList.contains("is-busy")) return;
    if (!form.reportValidity()) return;
    const relationship = form.querySelector<HTMLInputElement>('input[name="relationship"]:checked')?.value || "";
    const button = form.querySelector<HTMLButtonElement>('button[type="submit"]');
    const idleLabel = button?.textContent || "Send dispute";
    form.classList.add("is-busy");
    if (button) {
      button.disabled = true;
      button.textContent = "Sending…";
    }
    say("Sending…");
    try {
      const res = await fetch(form.action, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          ref: field("ref")?.value.trim() || "",
          name: field("name")?.value.trim() || "",
          email: field("email")?.value.trim() || "",
          relationship,
          message: field("message")?.value.trim() || "",
          company_site: field("company_site")?.value || "",
        }),
      });
      if (res.status === 404 || res.status === 405) {
        // This copy of the site has no server (the GitHub Pages mirror): preserve the reader's text and link to the live form.
        if (status) {
          status.classList.remove("ok");
          status.classList.add("error");
          const fallback = form.dataset.fallback;
          const liveUrl = `https://auranews.pages.dev/dispute/${ref ? `?ref=${encodeURIComponent(ref)}` : ""}`;
          const liveLink = document.createElement("a");
          liveLink.className = "link";
          liveLink.href = liveUrl;
          liveLink.textContent = "submit on the live site";
          const nodes: (string | Node)[] = [
            "This form isn’t active on this static copy of the site. Your message is still here — please ",
            liveLink,
          ];
          if (fallback) {
            const fbLink = document.createElement("a");
            fbLink.className = "link";
            fbLink.href = fallback;
            fbLink.target = "_blank";
            fbLink.rel = "noopener noreferrer";
            fbLink.textContent = "open a public correction request (opens in a new tab)";
            nodes.push(" or ", fbLink);
          }
          nodes.push(".");
          status.replaceChildren(...nodes);
        }
      } else if (res.ok) {
        const body = (await res.json().catch(() => ({}))) as { message?: string };
        say(body.message || "Thank you. Your message has been received.", "ok");
        form.reset();
        syncCount();
      } else {
        const body = (await res.json().catch(() => ({}))) as { error?: string };
        say(body.error || "Something went wrong. Please try again in a moment.", "error");
      }
    } catch {
      say("You seem to be offline. Please try again.", "error");
    } finally {
      form.classList.remove("is-busy");
      if (button) {
        button.disabled = false;
        button.textContent = idleLabel;
      }
    }
  });
});
