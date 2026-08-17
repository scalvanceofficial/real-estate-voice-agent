const form = document.getElementById("leadForm");
const result = document.getElementById("result");
const submitButton = form?.querySelector("button[type='submit']");
const header = document.querySelector(".site-header");
const menuToggle = document.querySelector(".menu-toggle");
const siteNav = document.getElementById("siteNav");

function showResult(message, type = "") {
  if (!result) return;
  result.textContent = message;
  result.className = `result ${type}`.trim();
}

function closeMobileMenu() {
  siteNav?.classList.remove("open");
  menuToggle?.setAttribute("aria-expanded", "false");
  document.body.classList.remove("menu-open");
}

menuToggle?.addEventListener("click", () => {
  const open = !siteNav.classList.contains("open");
  siteNav.classList.toggle("open", open);
  menuToggle.setAttribute("aria-expanded", String(open));
  document.body.classList.toggle("menu-open", open);
});

document.querySelectorAll(".site-nav a").forEach((link) => {
  link.addEventListener("click", closeMobileMenu);
});

window.addEventListener("scroll", () => {
  header?.classList.toggle("scrolled", window.scrollY > 18);
}, { passive: true });

if (form) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();

    showResult("Submitting your enquiry...");

    if (submitButton) {
      submitButton.disabled = true;
      submitButton.innerHTML = "Submitting...";
    }

    const formData = new FormData(form);
    const payload = Object.fromEntries(formData.entries());

    [
      "email",
      "city",
      "budget",
      "preferred_visit_date",
      "preferred_visit_time",
      "notes",
    ].forEach((key) => {
      if (!payload[key]) payload[key] = null;
    });

    delete payload.consent;

    try {
      const response = await fetch("/api/leads", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });

      let data;
      try {
        data = await response.json();
      } catch {
        throw new Error(`Server returned HTTP ${response.status}.`);
      }

      if (!response.ok) {
        throw new Error(data.detail || "Unable to submit your enquiry.");
      }

      showResult(
        `${data.message} Reference #${data.id}. Our property consultant will call after about 2 minutes.`,
        "success"
      );

      form.reset();
    } catch (error) {
      console.error("Lead submission failed:", error);
      showResult(
        error instanceof Error
          ? error.message
          : "Unable to submit your enquiry. Please try again.",
        "error"
      );
    } finally {
      if (submitButton) {
        submitButton.disabled = false;
        submitButton.innerHTML = "Request a call <span>→</span>";
      }
    }
  });
}
