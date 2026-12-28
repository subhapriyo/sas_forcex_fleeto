// Customer list (Desk) — client ask, 28-Dec-2026: show "Business Partner" instead of "Customer"
// on THIS screen only (breadcrumb, browser tab title, "Add Customer" button). The doctype itself,
// and every other place it's referenced (Sales Order's Customer field, reports, etc.), is untouched.
//
// NOTE: an earlier version of this file used a MutationObserver watching the page header to keep
// the relabel applied across re-renders. That observer caused a real browser-tab hang/crash on
// this page (confirmed 28-Dec-2026) and was removed. This version is deliberately observer-free:
// it relabels once on load (with a few short, bounded retries, since the header and the
// primary-action button render asynchronously and aren't all present the instant onload fires),
// and again whenever Frappe's own list-view refresh runs — both are one-shot, finite operations
// with no risk of a self-triggering loop.

frappe.listview_settings["Customer"] = Object.assign(frappe.listview_settings["Customer"] || {}, {
    onload(listview) {
        // Bounded retries: breadcrumb/title render early, but the primary-action ("Add Customer")
        // button can take noticeably longer (it waits on a permission check), so retry out to ~3s.
        [0, 150, 400, 900, 1600, 3000].forEach((delay) => setTimeout(fx_relabel_customer_list, delay));

        // Re-apply after each real list-view refresh (sort/filter/page-size changes etc).
        // This is event-driven (fires once per actual refresh call), not DOM-mutation-driven,
        // so it cannot create a feedback loop the way a MutationObserver can.
        if (listview && typeof listview.refresh === "function" && !listview.__fx_relabel_wrapped) {
            const original_refresh = listview.refresh.bind(listview);
            listview.refresh = function (...args) {
                const result = original_refresh(...args);
                setTimeout(fx_relabel_customer_list, 0);
                return result;
            };
            listview.__fx_relabel_wrapped = true;
        }
    },
});

function fx_relabel_customer_list() {
    // Breadcrumb trail item
    document.querySelectorAll(".page-head .es-breadcrumbs__label").forEach((el) => {
        if (el.textContent.trim() === "Customer") el.textContent = "Business Partner";
    });

    // Browser tab title
    if (document.title === "Customer") document.title = "Business Partner";

    // "Add Customer" primary button label (the hidden-xs full label span).
    // Leave the separate short "Add" form (shown on narrow screens) untouched.
    document.querySelectorAll('.page-head .es-button__label[data-label="Add%20Customer"]').forEach((el) => {
        if (el.textContent.trim() === "Add Customer") el.textContent = "Add Business Partner";
    });
}
