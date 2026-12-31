"""Client ask, 1-Jan-2027: the job card showed the ticket number twice; show it once, linked."""

import json
import os
import shutil
import subprocess
import unittest

_JS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "doctype", "fx_job_card", "fx_job_card.js")

_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
let handlers; const toggled = {}, dfs = {};
const frappe = {
	ui: { form: { on: (dt, h) => { handlers = h; } } },
	meta: { get_docfield: (dt, f) => (dfs[f] = dfs[f] || {}) },
	utils: { escape_html: (s) => String(s).replace(/</g, "&lt;") },
};
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), vm.createContext({ frappe, __: (s) => s }));
// a submitted card, so nothing else on the form (location, buttons) is in play
handlers.refresh({
	doc: { docstatus: 1, ticket: "0022" }, doctype: "FX Job Card", set_query: () => {},
	toggle_display: (f, show) => (toggled[f] = show), refresh_field: () => {},
});
const format = dfs.ticket_no.formatter;
console.log(JSON.stringify({
	toggled,
	linked: format("0022", {}, {}, { ticket: "0022" }),
	unlinked: format("<22", {}, {}, {}),
	blank: format("", {}, {}, {}),
}));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestJobCardShowsTheTicketOnce(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = subprocess.run(["node", "-e", _HARNESS, _JS], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0, run.stderr
        cls.out = json.loads(run.stdout)

    def test_only_the_ticket_number_is_shown(self):
        self.assertEqual(self.out["toggled"], {"ticket": False})

    # a new tab, as on the booking form, so an unsaved card is not lost
    def test_the_number_opens_the_ticket(self):
        self.assertEqual(self.out["linked"], '<a href="/helpdesk/tickets/0022" target="_blank" title="Open ticket">0022</a>')
        self.assertEqual((self.out["unlinked"], self.out["blank"]), ("&lt;22", ""))
