async function apiRequest(url, options = {}) {
  const config = {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  };
  const response = await fetch(url, config);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || `Request failed with status ${response.status}`);
  }
  return data;
}

function showAlert(elementId, message, type = "success") {
  const el = document.getElementById(elementId);
  if (!el) return;
  el.textContent = message;
  el.className = `alert show ${type === "error" ? "alert-error" : "alert-success"}`;
}

function hideAlert(elementId) {
  const el = document.getElementById(elementId);
  if (!el) return;
  el.className = "alert";
  el.textContent = "";
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function roleBadgeHtml(role) {
  const r = String(role || "").toLowerCase();
  let cls = "badge";
  if (r.includes("batsman")) cls += " badge-batsman";
  else if (r.includes("bowler")) cls += " badge-bowler";
  else if (r.includes("all-rounder") || r.includes("all rounder")) cls += " badge-all-rounder";
  else if (r.includes("wicket")) cls += " badge-wicketkeeper";
  return `<span class="${cls}">${escapeHtml(role)}</span>`;
}

function setActiveNav() {
  const path = window.location.pathname;
  document.querySelectorAll(".nav-links a").forEach((link) => {
    if (link.getAttribute("href") === path) {
      link.classList.add("active");
    }
  });
}

document.addEventListener("DOMContentLoaded", setActiveNav);
