// "All tickets (full details)" link in the ForceX Helpdesk sidebar (added by
// integrations/helpdesk_desk_link.py). Helpdesk redraws its sidebar often, so a
// MutationObserver puts the link back whenever it disappears.
(function () {
  var URL_ = "/desk/helpdesk/hd-ticket";
  var LABEL = "All tickets (full details)";
  var ID = "fx-desk-helpdesk-link";
  var ICON =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></svg>';

  function mainNav() {
    var navs = document.querySelectorAll("nav");
    for (var i = 0; i < navs.length; i++) {
      var kids = navs[i].children;
      for (var j = 0; j < kids.length; j++) {
        if ((kids[j].textContent || "").trim() === "Tickets") return navs[i];
      }
    }
    return null;
  }

  function relabel(node, from, to) {
    var walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      if (walker.currentNode.nodeValue.trim() === from) {
        walker.currentNode.nodeValue = to;
        return;
      }
    }
  }

  function add() {
    if (document.getElementById(ID)) return;
    var nav = mainNav();
    if (!nav) return;
    var tpl = null;
    for (var i = nav.children.length - 1; i >= 0; i--) {
      var t = (nav.children[i].textContent || "").trim();
      if (t && t !== "Tickets") { tpl = nav.children[i]; break; }
    }
    if (!tpl) return;
    var item = tpl.cloneNode(true);
    item.id = ID;
    item.removeAttribute("aria-current");
    item.setAttribute("title", "Open the ticket list in ForceX Desk");
    relabel(item, (tpl.textContent || "").trim(), LABEL);
    var svg = item.querySelector("svg");
    if (svg) {
      var holder = document.createElement("span");
      holder.innerHTML = ICON;
      var icon = holder.firstChild;
      icon.setAttribute("class", svg.getAttribute("class") || "size-4");
      svg.replaceWith(icon);
    }
    item.addEventListener(
      "click",
      function (e) {
        e.preventDefault();
        e.stopPropagation();
        if (e.ctrlKey || e.metaKey) window.open(URL_, "_blank");
        else window.location.href = URL_;
      },
      true
    );
    nav.appendChild(item);
  }

  new MutationObserver(add).observe(document.documentElement, { childList: true, subtree: true });
  add();
})();
