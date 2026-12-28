// FLEETO inside ForceX Helpdesk: Helpdesk is the ONE place agents work on tickets
// (review 3-Dec-2026). Injected by integrations/helpdesk_desk_link.py for Desk users.
//   1. window.fxClaimPanel(ticket): the "Parts & evidence" button opens this panel. Add or remove
//      claimed parts, upload the invoice and photos, decide goodwill, open linked documents.
//   2. "Export" button on the ticket list: downloads the tickets shown, as Excel.
// Every rule stays on the server (integrations/helpdesk.py); this file only draws and calls.
(function () {
  var API = "/api/method/sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk.";
  var CSS =
    ".fx-ov{position:fixed;inset:0;background:rgba(15,23,42,.45);z-index:9999;display:flex;align-items:flex-start;justify-content:center;overflow:auto;padding:40px 16px}" +
    ".fx-pn{background:#fff;color:#1f2937;border-radius:12px;width:760px;max-width:100%;box-shadow:0 20px 50px rgba(0,0,0,.25);font:14px/1.45 system-ui,sans-serif;" +
    // Fits the window: header stays, the contents scroll inside the panel (not the page behind it)
    "max-height:calc(100vh - 80px);display:flex;flex-direction:column;overflow:hidden}" +
    ".fx-pn>.fx-hd{flex:none}.fx-pn>.fx-bd{flex:1 1 auto;min-height:0;overflow-y:auto;overscroll-behavior:contain}" +
    ".fx-hd{display:flex;justify-content:space-between;align-items:center;padding:16px 20px;border-bottom:1px solid #e5e7eb}" +
    ".fx-hd h2{margin:0;font-size:17px}.fx-bd{padding:16px 20px}.fx-sec{margin:0 0 18px}.fx-sec h3{font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:#6b7280;margin:0 0 8px}" +
    ".fx-tb{width:100%;border-collapse:collapse}.fx-tb td,.fx-tb th{border-bottom:1px solid #f1f5f9;padding:6px 4px;text-align:left;vertical-align:top}.fx-tb th{font-size:12px;color:#6b7280;font-weight:600}" +
    ".fx-b{border:1px solid #d1d5db;background:#fff;border-radius:7px;padding:5px 10px;cursor:pointer;font-size:13px}.fx-b:hover{background:#f9fafb}" +
    ".fx-p{background:#ea6b16;border-color:#ea6b16;color:#fff}.fx-p:hover{background:#d45f12}.fx-d{color:#b91c1c}" +
    ".fx-in{border:1px solid #d1d5db;border-radius:7px;padding:6px 8px;font-size:13px;width:100%;box-sizing:border-box}" +
    ".fx-row{display:grid;grid-template-columns:1.2fr 2fr auto auto;gap:8px;align-items:center}" +
    ".fx-pill{display:inline-block;border-radius:999px;padding:1px 8px;font-size:12px;background:#eef2ff;color:#3730a3}" +
    ".fx-ok{background:#dcfce7;color:#166534}.fx-warn{background:#fef3c7;color:#92400e}.fx-err{color:#b91c1c;margin-top:8px}" +
    ".fx-ev{display:grid;grid-template-columns:1fr 1.6fr auto;gap:8px;align-items:center;padding:6px 0;border-bottom:1px solid #f1f5f9}";

  function el(tag, attrs, kids) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === "text") e.textContent = attrs[k];
      else if (k.slice(0, 2) === "on") e.addEventListener(k.slice(2), attrs[k]);
      else e.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { if (c) e.appendChild(c); });
    return e;
  }

  function csrf() {
    var m = document.cookie.match(/(?:^|; )csrf_token=([^;]*)/);
    return (window.csrf_token) || (m ? decodeURIComponent(m[1]) : "");
  }

  function post(method, args) {
    var body = new URLSearchParams();
    Object.keys(args || {}).forEach(function (k) { body.append(k, args[k] == null ? "" : args[k]); });
    return fetch(API + method, { method: "POST", credentials: "include",
      headers: { "X-Frappe-CSRF-Token": csrf(), "Accept": "application/json" }, body: body })
      .then(function (r) { return r.json().then(function (j) {
        if (!r.ok || j.exc) {
          var msg = "Not allowed";
          try { msg = JSON.parse(JSON.parse(j._server_messages)[0]).message; } catch (e) {}
          throw new Error(msg.replace(/<[^>]+>/g, ""));
        }
        return j.message;
      }); });
  }

  function upload(file) {
    var fd = new FormData();
    fd.append("file", file, file.name);
    fd.append("is_private", "1");
    return fetch("/api/method/upload_file", { method: "POST", credentials: "include",
      headers: { "X-Frappe-CSRF-Token": csrf() }, body: fd })
      .then(function (r) { return r.json(); })
      .then(function (j) { if (!j.message) throw new Error("Upload failed"); return j.message.file_url; });
  }

  // ---------------------------------------------------------------- 1. Parts & evidence panel
  function pill(text) {
    var cls = /Active|To Return|To Inspect/.test(text || "") ? " fx-ok" : /Expired|Goodwill|Rejected/.test(text || "") ? " fx-warn" : "";
    return el("span", { "class": "fx-pill" + cls, text: text || "-" });
  }

  function section(title, kids) {
    return el("div", { "class": "fx-sec" }, [el("h3", { text: title })].concat(kids));
  }

  function partsSection(claim, act) {
    var rows = claim.parts.map(function (p) {
      var buttons = [];
      if (p.removable) buttons.push(el("button", { "class": "fx-b fx-d", text: "Remove",
        onclick: function () { act("remove_part", { part: p.name }); } }));
      if (claim.may_decide_goodwill && p.state === "Goodwill Pending") {
        buttons.push(el("button", { "class": "fx-b", text: "Approve goodwill",
          onclick: function () { act("decide_goodwill", { part: p.name, approve: 1 }); } }));
        buttons.push(el("button", { "class": "fx-b fx-d", text: "Refuse",
          onclick: function () { act("decide_goodwill", { part: p.name, approve: 0 }); } }));
      }
      // Was a Desk-form button: a new Material Inspection filled with ticket and serial,
      // or the one already started for this part (never a second one).
      var inspect = p.inspect || [];
      if (claim.may_inspect && inspect[0] === "new") {
        buttons.push(el("a", { "class": "fx-b", target: "_blank", text: "Inspect",
          href: "/desk/fx-material-inspection/new?ticket=" + encodeURIComponent(claim.ticket) +
            "&serial_no=" + encodeURIComponent(p.serial_no) }));
      } else if (inspect[0] === "continue") {
        buttons.push(el("a", { "class": "fx-b", target: "_blank", text: "Continue inspection",
          href: "/desk/fx-material-inspection/" + encodeURIComponent(inspect[1]) }));
      }
      return el("tr", {}, [el("td", { text: p.serial_no }), el("td", { text: p.component_type || "" }),
        el("td", { text: p.issue || "" }), el("td", {}, [pill(p.warranty_status)]), el("td", {}, [pill(p.state)]),
        el("td", {}, buttons)]);
    });
    var table = el("table", { "class": "fx-tb" }, [el("tr", {}, ["Serial No", "Component", "Issue", "Warranty", "State", ""]
      .map(function (h) { return el("th", { text: h }); }))].concat(rows.length ? rows
      : [el("tr", {}, [el("td", { colspan: "6", text: "No parts yet. Add the faulty part below." })])]));
    var serial = el("input", { "class": "fx-in", placeholder: "Serial number of the faulty part" });
    var issue = el("input", { "class": "fx-in", placeholder: "What is wrong with it?" });
    var gw = el("input", { type: "checkbox", title: "Ask for goodwill if out of warranty" });
    // Bug found live, 16-Dec-2026: add_part() throws "Serial ... is not on this vehicle in
    // Konnect. Enter a Part Override Reason on that part." whenever the serial isn't a Konnect
    // match, but there was no field here to collect one - the panel had no way past that error.
    var override = el("input", { "class": "fx-in",
      placeholder: "Override reason (only if this serial isn't on the vehicle in Konnect)" });
    var add = el("button", { "class": "fx-b fx-p", text: "Add part", onclick: function () {
      if (!serial.value.trim()) { serial.focus(); return; }
      act("add_part", { serial_no: serial.value.trim(), issue: issue.value, goodwill_requested: gw.checked ? 1 : 0,
        override_reason: override.value.trim() });
    } });
    // The vehicle's own parts from Konnect (by chassis no): click one to fill the serial, then describe the issue.
    var picks = (claim.vehicle_parts || []).map(function (v) {
      return el("button", { "class": "fx-b", style: "margin:0 6px 6px 0", title: "Use this serial number",
        text: (v.component_type ? v.component_type + " " : "") + v.serial_no,
        onclick: function () { serial.value = v.serial_no; issue.focus(); } });
    });
    var fromVehicle = picks.length ? el("div", { style: "margin-top:10px;font-size:12px" },
      [el("div", { style: "margin-bottom:6px;color:#6b7280", text: "Parts on this vehicle (Konnect):" })].concat(picks)) : null;
    var kids = [table];
    if (fromVehicle) kids.push(fromVehicle);
    kids.push(el("div", { "class": "fx-row", style: "margin-top:10px" },
      [serial, issue, el("label", { style: "white-space:nowrap;font-size:12px" }, [gw, document.createTextNode(" Goodwill")]), add]));
    kids.push(el("div", { style: "margin-top:6px" }, [override]));
    return section("Claimed parts", kids);
  }

  function evidenceSection(claim, act, busy) {
    var rows = claim.evidence.map(function (ev) {
      var input = el("input", { type: "file", style: "display:none", accept: "image/*,.pdf",
        onchange: function () {
          if (!input.files[0]) return;
          busy("Uploading " + input.files[0].name + " ...");
          upload(input.files[0]).then(function (url) { act("set_evidence", { field: ev.field, file_url: url }); })
            .catch(function (e) { busy(e.message, true); });
        } });
      var current = ev.file ? el("a", { href: ev.file, target: "_blank", text: ev.file.split("/").pop() })
        : el("span", { style: "color:#9ca3af", text: "Not attached" });
      var btns = el("span", {}, [input, el("button", { "class": "fx-b", text: ev.file ? "Replace" : "Upload",
        onclick: function () { input.click(); } })]);
      if (ev.file) btns.appendChild(el("button", { "class": "fx-b fx-d", text: "Remove", style: "margin-left:6px",
        onclick: function () { act("set_evidence", { field: ev.field, file_url: "" }); } }));
      return el("div", { "class": "fx-ev" }, [el("strong", { text: ev.label }), current, btns]);
    });
    return section("Evidence", rows);
  }

  function linkedSection(claim) {
    var kids = [];
    Object.keys(claim.linked).forEach(function (label) {
      var group = claim.linked[label];
      if (!group.rows.length) return;
      var slug = group.doctype.toLowerCase().replace(/ /g, "-");
      kids.push(el("div", { style: "margin:4px 0" }, [el("strong", { text: label + ": " })].concat(group.rows.map(function (r) {
        var state = r.state; // worked out on the server (linked_state), so the panel and tests agree
        return el("span", { style: "margin-right:10px" }, [el("a", { href: "/desk/" + slug + "/" + r.name, target: "_blank",
          text: r.name }), document.createTextNode(" "), pill(state)]);
      }))));
    });
    return kids.length ? section("Linked documents", kids) : null;
  }

  window.fxClaimPanel = function (ticket) {
    if (!document.getElementById("fx-css")) document.head.appendChild(el("style", { id: "fx-css", text: CSS }));
    var body = el("div", { "class": "fx-bd", text: "Loading ..." });
    var msg = el("div", { "class": "fx-err" });
    var changed = false;
    var overlay = el("div", { "class": "fx-ov", onclick: function (e) { if (e.target === overlay) close(); } }, [
      el("div", { "class": "fx-pn" }, [
        el("div", { "class": "fx-hd" }, [el("h2", { text: "Parts & evidence · Ticket " + ticket }),
          el("button", { "class": "fx-b", text: "Close", onclick: function () { close(); } })]),
        body, el("div", { style: "padding:0 20px 16px" }, [msg])])]);
    function close() { overlay.remove(); if (changed) window.location.reload(); }
    function busy(text, isError) { msg.textContent = text || ""; msg.style.color = isError ? "#b91c1c" : "#374151"; }
    function draw(claim) {
      busy("");
      body.innerHTML = "";
      if (claim.type === "Warranty") {
        body.appendChild(partsSection(claim, act));
        body.appendChild(evidenceSection(claim, act, busy));
      }
      var linked = linkedSection(claim);
      if (linked) body.appendChild(linked);
      if (!body.children.length) body.appendChild(el("p", { text: "Nothing linked to this ticket yet." }));
    }
    function act(method, args) {
      busy("Saving ...");
      args.ticket = ticket;
      post(method, args).then(function (claim) {
        changed = true;
        return method === "decide_goodwill" ? post("get_claim", { ticket: ticket }) : claim;
      }).then(draw).catch(function (e) { busy(e.message, true); });
    }
    document.body.appendChild(overlay);
    post("get_claim", { ticket: ticket }).then(draw).catch(function (e) { body.textContent = e.message; });
  };

  // ---------------------------------------------------------------- 2. Export on the ticket list
  // Frappe's own export (frappe.desk.reportview.export_query): the server applies the user's
  // permissions and the HD Ticket "export" right, so nobody downloads what they cannot read.
  var EXPORT_FIELDS = ["name", "subject", "ticket_type", "fx_stage", "status", "priority", "customer",
    "fx_complaint_nature", "fx_claim_for", "fx_distributor", "fx_dealer", "fx_cnf", "fx_chassis_no",
    "fx_mobile", "fx_vehicle", "fx_odometer_km", "fx_parts_summary", "opening_date", "modified"];

  function exportTickets() {
    var form = el("form", { method: "POST", action: "/api/method/frappe.desk.reportview.export_query", target: "_blank" });
    var data = { doctype: "HD Ticket", file_format_type: "Excel", title: "FLEETO Tickets",
      fields: JSON.stringify(EXPORT_FIELDS.map(function (f) { return "`tabHD Ticket`.`" + f + "`"; })),
      filters: "[]", order_by: "`tabHD Ticket`.`modified` desc", csrf_token: csrf() };
    Object.keys(data).forEach(function (k) { form.appendChild(el("input", { type: "hidden", name: k, value: data[k] })); });
    document.body.appendChild(form);
    form.submit();
    form.remove();
  }

  function addExportButton() {
    if (!/^\/helpdesk\/tickets\/?$/.test(location.pathname) || document.getElementById("fx-export")) return;
    var create = Array.prototype.find.call(document.querySelectorAll("button"), function (b) {
      return b.textContent.trim() === "Create" && b.getBoundingClientRect().top < 60;
    });
    if (!create) return;
    var btn = create.cloneNode(true);
    btn.id = "fx-export";
    btn.title = "Download these tickets as an Excel file";
    var walker = document.createTreeWalker(btn, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) if (walker.currentNode.nodeValue.trim() === "Create") walker.currentNode.nodeValue = "Export";
    // Same shape as Create: swap its "+" icon for a download icon, and leave a gap between the two.
    var svg = btn.querySelector("svg");
    if (svg) {
      svg.setAttribute("viewBox", "0 0 24 24");
      svg.setAttribute("fill", "none");
      svg.setAttribute("stroke", "currentColor");
      svg.innerHTML = '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/>' +
        '<line x1="12" x2="12" y1="15" y2="3"/>';
    }
    btn.style.marginRight = "8px";
    btn.addEventListener("click", function (e) { e.preventDefault(); e.stopPropagation(); exportTickets(); }, true);
    create.parentNode.insertBefore(btn, create);
  }

  // ---- Stepper: the ticket's road from start to end, drawn once per ticket page ----
  var STEP_STYLE = ".fx-steps{display:flex;gap:0;overflow-x:auto;padding:10px 8px 6px;border-bottom:1px solid #e5e7eb}" +
    ".fx-step{flex:1 1 0;min-width:52px;position:relative;text-align:center;font-size:11px;color:#6b7280}" +
    ".fx-step:before{content:'';position:absolute;top:11px;left:-50%;width:100%;height:2px;background:#d1d5db;z-index:0}" +
    ".fx-step:first-child:before{display:none}" +
    ".fx-dot{position:relative;z-index:1;display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;" +
    "border-radius:11px;background:#fff;border:2px solid #d1d5db;font-weight:700;font-size:11px}" +
    ".fx-step b{display:block;margin-top:4px;padding:0 2px;font-weight:600;line-height:1.2;color:#374151}" +
    ".fx-step small{display:block;padding:0 2px;font-size:10px;line-height:1.25;color:#6b7280;" +
    "white-space:nowrap;overflow:hidden;text-overflow:ellipsis}" +
    ".fx-step.done .fx-dot{background:#0B2A4A;border-color:#0B2A4A;color:#fff}.fx-step.done:before{background:#0B2A4A}" +
    ".fx-step.current .fx-dot{background:#F07C1E;border-color:#F07C1E;color:#fff;box-shadow:0 0 0 4px rgba(240,124,30,.2)}" +
    ".fx-step.current:before{background:#0B2A4A}.fx-step.current b{color:#F07C1E}" +
    ".fx-step.skipped .fx-dot{border-style:dashed}.fx-step.skipped b{color:#9ca3af;font-weight:500}" +
    ".fx-step.rejected .fx-dot{background:#b91c1c;border-color:#b91c1c;color:#fff}.fx-step.rejected b{color:#b91c1c}" +
    ".fx-assign-btn{display:inline-flex;align-items:center;background:#F07C1E;color:#fff;" +
    "text-decoration:none;font-size:13px;font-weight:600;padding:5px 12px;border-radius:6px;" +
    "height:1.75rem;box-sizing:border-box}.fx-assign-btn:hover{background:#d96c12}";

  function stepDot(st, i) {
    return { done: "\u2713", current: String(i + 1), rejected: "\u2715", skipped: "\u2013" }[st.state] || String(i + 1);
  }

  function addStepper() {
    var m = location.pathname.match(/^\/helpdesk\/tickets\/([^/]+)\/?$/);
    if (!m || m[1] === "new") return;
    var ticket = decodeURIComponent(m[1]);
    var existing = document.getElementById("fx-steps");
    if (existing && existing.getAttribute("data-ticket") === ticket) return;
    var oldAssign = document.getElementById("fx-assign-box");
    if (oldAssign) oldAssign.remove();
    // Anchor: the full-width header row holding Helpdesk's Activity / Emails / Comments tabs. Climb from
    // the Activity tab to the first element whose parent stacks its children vertically (the conversation
    // column), so the stepper gets its own full-width row above the tabs instead of squeezing in beside them.
    var tab = Array.prototype.find.call(document.querySelectorAll("button"), function (b) { return b.textContent.trim() === "Activity"; });
    var bar = tab;
    while (bar && bar.parentElement && bar.parentElement !== document.body &&
           getComputedStyle(bar.parentElement).flexDirection !== "column") bar = bar.parentElement;
    if (!bar || !bar.parentElement || bar.parentElement === document.body) return;
    if (existing) existing.remove();
    if (!document.getElementById("fx-steps-css")) document.head.appendChild(el("style", { id: "fx-steps-css", text: STEP_STYLE }));
    var strip = el("nav", { id: "fx-steps", "class": "fx-steps", "data-ticket": ticket, "aria-label": "Ticket progress" });
    bar.parentElement.insertBefore(strip, bar);
    post("get_steps", { ticket: ticket }).then(function (steps) {
      if (!steps || !steps.length) { strip.remove(); return; }
      steps.forEach(function (st, i) {
        var tip = st.stage + (st.by ? " \u2014 " + st.by + ", " + st.at : st.state === "skipped" ? " \u2014 skipped" : "");
        var attrs = { "class": "fx-step " + st.state, title: tip };
        if (st.state === "current") attrs["aria-current"] = "step"; // screen readers announce where the ticket is
        // Who and when under each step (review sheet F: User / Date / Time); the tooltip keeps the full text.
        var parts = [el("span", { "class": "fx-dot", text: stepDot(st, i) }), el("b", { text: st.label })];
        if (st.by) parts.push(el("small", { text: st.by }));
        // "Thu, Nov 5, 2026 4:32 PM" -> "Nov 5, 2026" and "4:32 PM" on their own lines, to fit a
        // narrow step (the tooltip keeps the weekday)
        var at = /^(?:\w{3}, )?(.*\d{4}) (.+)$/.exec(st.at || "");
        if (at) {
          parts.push(el("small", { text: at[1] }));
          parts.push(el("small", { text: at[2] }));
        } else if (st.at) {
          parts.push(el("small", { text: st.at }));
        }
        strip.appendChild(el("div", attrs, parts));
      });
      // "Assign Technician" (client ask, 25-Dec-2026): the one stage whose only remaining
      // action is booking a technician visit -- opens the booking form, ready to assign, in a
      // new tab, same pattern as the "Inspect" link above for Material Inspection.
      var current = steps.find(function (s) { return s.state === "current"; });
      if (current && current.stage === "Tech Co Replied") {
        // Same header row as "Mark as Resolved" and the status pill: the first dropdown trigger
        // in #app-header with visible text is the status pill (the other, textless one, is the
        // "..." menu) -- insert right before it, in its own flex row, so it sits with the other
        // ticket-level actions instead of competing with the stepper below.
        var header = document.getElementById("app-header");
        var triggers = header ? header.querySelectorAll('button[id^="reka-dropdown-menu-trigger"]') : [];
        var pill = Array.prototype.find.call(triggers, function (b) { return b.textContent.trim() !== ""; });
        if (pill && pill.parentElement) {
          var link = el("a", { id: "fx-assign-box", "class": "fx-assign-btn",
            href: "/desk/fx-technician-booking/new?ticket=" + encodeURIComponent(ticket),
            target: "_blank", text: "Assign Technician" });
          pill.parentElement.insertBefore(link, pill);
        }
      }
    }).catch(function () { strip.remove(); });
  }

  // ---- Business Partners / Customers: two distinct sidebar rows (client ask, 28-Dec-2026,
  // supersedes the 17-Dec-2026 single-row version). Alongside Helpdesk's native "Customers" row
  // (the End Customer / HD Customer list) we add a "Business Partners" row for the real Customer
  // master (Dealer/Distributor/C&F - integrations/helpdesk.py:PARTY_GROUPS), and a "FLEETO
  // Desk" row back to the main Desk workspace, since agents otherwise have no way back there
  // from the Helpdesk portal.
  //
  // Later the same day, the client asked for the native "Customers" row itself to open the
  // HD Customer *Desk* list view (/desk/helpdesk/hd-customer) instead of Helpdesk's own
  // built-in /helpdesk/customers screen. That native row is a Vue <button> with its own
  // click handler, not a plain <a>, so it can't be redirected by changing an href - instead
  // interceptCustomersButton() below listens on the document in the CAPTURE phase (which
  // always runs before a listener on the button itself), and when the click is this one
  // button, stops it there and opens the Desk list view in a new tab instead.
  function addCustomerListLink() {
    if (document.getElementById("fx-customer-list")) return;
    var items = document.querySelectorAll('[data-slot="sidebar-item"]');
    var customers = Array.prototype.find.call(items, function (it) {
      return /customers/i.test(it.textContent || "") && !it.id;
    });
    if (!customers || !customers.parentNode) return;
    var link = el("a", { id: "fx-customer-list", href: "/desk/forcex-fleeto/customer", target: "_blank",
      "data-slot": "sidebar-item", "class": customers.className,
      style: "text-decoration:none;display:block" });
    link.appendChild(customers.cloneNode(true).firstElementChild || customers.cloneNode(true));
    link.innerHTML = link.innerHTML.replace(/Customers/g, "Business Partners");
    customers.parentNode.insertBefore(link, customers.nextSibling);
  }

  function addDeskLink() {
    if (document.getElementById("fx-desk-link")) return;
    var items = document.querySelectorAll('[data-slot="sidebar-item"]');
    var anchor = document.getElementById("fx-customer-list") ||
      Array.prototype.find.call(items, function (it) { return /customers/i.test(it.textContent || ""); });
    if (!anchor || !anchor.parentNode) return;
    var link = el("a", { id: "fx-desk-link", href: "/desk/forcex-fleeto/", target: "_blank",
      "data-slot": "sidebar-item", "class": anchor.className,
      style: "text-decoration:none;display:block" });
    link.appendChild(anchor.cloneNode(true).firstElementChild || anchor.cloneNode(true));
    link.innerHTML = link.innerHTML.replace(/Business Partners|Customers/g, "FLEETO Desk");
    anchor.parentNode.insertBefore(link, anchor.nextSibling);
  }

  // ---- Status colours: the client's shades (9 Dec) on Helpdesk's status dots ----
  // Helpdesk colours a status dot (a 16px svg with one circle) with a palette class from the status's
  // colour (install.HELPDESK_STATUSES gives each status its own palette colour). We only recolour
  // those dots; if Helpdesk renames the classes, the dots fall back to the palette colours.
  var STATUS_SHADES = {
    red: "#FF0000",     // Open
    blue: "#00B0F0",    // Replied
    yellow: "#F4B183",  // Assigned to Tech Coordinator (light orange)
    amber: "#BF8F00",   // Visit Scheduled (dark gold)
    teal: "#92D050",    // Visited (light green)
    green: "#00B050",   // Resolved
    gray: "#9CA3AF",    // Closed
  };
  function addStatusShades() {
    if (document.getElementById("fx-status-css")) return;
    var css = Object.keys(STATUS_SHADES).map(function (p) {
      return 'svg[class~="!text-' + p + '-500"]:has(> circle[r="3.5"]){color:' + STATUS_SHADES[p] + " !important}";
    }).join("");
    document.head.appendChild(el("style", { id: "fx-status-css", text: css }));
  }

  // ---- Activity: the full date and time beside Helpdesk's "x hours ago" (client, 9 Dec) ----
  // Each activity item has the id "email:<name>" or "comment:<name>"; the server gives their times.
  // Shown with CSS (a data attribute), so Helpdesk's own text and its updates are left untouched.
  var AGO = /^(\d+|an?|few) (second|minute|hour|day|week|month|year)s? ago$|^just now$/i;
  var times = { ticket: null, map: {}, asked: {} };
  function addActivityTimes() {
    var m = location.pathname.match(/^\/helpdesk\/tickets\/([^/]+)\/?$/);
    if (!m || m[1] === "new") return;
    var ticket = decodeURIComponent(m[1]);
    if (times.ticket !== ticket) times = { ticket: ticket, map: {}, asked: {} };
    var items = document.querySelectorAll('[id^="email:"],[id^="comment:"]');
    var missing = Array.prototype.some.call(items, function (it) { return !(it.id in times.map); });
    if (missing && !times.asked[items.length]) {
      times.asked[items.length] = true;   // once per count of items, not on every page change
      post("get_activity_times", { ticket: ticket }).then(function (map) {
        if (times.ticket !== ticket) return;
        times.map = map || {};
        addActivityTimes();
      }).catch(function () {});
    }
    Array.prototype.forEach.call(items, function (it) {
      var at = times.map[it.id];
      if (!at) return;
      Array.prototype.forEach.call(it.querySelectorAll("span"), function (s) {
        if (s.children.length || !AGO.test(s.textContent.trim())) return;
        if (s.getAttribute("data-fx-at") !== at) s.setAttribute("data-fx-at", at);
      });
    });
  }
  var AT_STYLE = "[data-fx-at]::before{content:attr(data-fx-at) ' · ';color:inherit}";

  function addPageStyles() {
    if (!document.getElementById("fx-at-css")) document.head.appendChild(el("style", { id: "fx-at-css", text: AT_STYLE }));
    addStatusShades();
  }

  new MutationObserver(function () { addExportButton(); addStepper(); addActivityTimes(); addCustomerListLink(); addDeskLink(); })
    .observe(document.documentElement, { childList: true, subtree: true });
  function interceptCustomersButton() {
    if (document.body.dataset.fxCustomersIntercepted) return;
    document.body.dataset.fxCustomersIntercepted = "1";
    document.addEventListener("click", function (e) {
      var items = document.querySelectorAll('[data-slot="sidebar-item"]');
      // The native item isn't a plain <button> - it's a styled <div role="button">, so match
      // by text (and no id, to skip our own injected "Business Partners"/"FLEETO Desk" rows).
      var customersBtn = Array.prototype.find.call(items, function (it) {
        return it.textContent.trim() === "Customers" && !it.id;
      });
      if (customersBtn && (e.target === customersBtn || customersBtn.contains(e.target))) {
        e.preventDefault();
        e.stopPropagation();
        if (e.stopImmediatePropagation) e.stopImmediatePropagation();
        window.open("/desk/helpdesk/hd-customer", "_blank");
      }
    }, true);
  }

  addPageStyles();
  addExportButton();
  addCustomerListLink();
  addDeskLink();
  interceptCustomersButton();
})();
