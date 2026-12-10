"use strict";
document.querySelector(".menu-toggle")?.addEventListener("click", function () {
  const open = document.body.classList.toggle("nav-open");
  this.setAttribute("aria-expanded", String(open));
});
document.querySelectorAll(".add-line").forEach(button => {
  button.addEventListener("click", () => {
    const list = button.previousElementSibling;
    const row = list.querySelector(".line-row").cloneNode(true);
    row.querySelectorAll("input").forEach(input => { input.value = input.name.includes("quantity") ? "1" : "0"; });
    list.append(row);
    row.querySelector("select")?.focus();
  });
});
document.addEventListener("click", event => {
  if (event.target.matches(".remove-line")) {
    const row = event.target.closest(".line-row");
    const minimum = row.querySelector('[name="line_account_id"]') ? 2 : 1;
    if (row.parentElement.children.length > minimum) row.remove();
  }
});
// Prevent accidental double submits while retaining the same command key on retries.
document.querySelectorAll("form[method='post']").forEach(form => {
  form.addEventListener("submit", () => {
    form.querySelectorAll("button:not([type='button'])").forEach(button => {
      button.disabled = true;
      button.textContent = "Working…";
    });
  });
});
document.querySelector("[role='alert'][tabindex]")?.focus();
