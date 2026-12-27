import json
import pathlib
import shutil
import subprocess
import unittest

BASE = pathlib.Path(__file__).parent.parent
WF = json.loads((BASE / "lead-agent-v3.json").read_text())
NODES = {n["name"]: n for n in WF["nodes"]}


class WorkflowAuditFixTests(unittest.TestCase):
    def test_core_nodes_enabled_only_optional_channel_sends_disabled(self):
        disabled = [n["name"] for n in WF["nodes"] if n.get("disabled")]
        self.assertEqual(len(disabled), 2)
        for name in disabled:
            self.assertTrue(name.startswith("OPTIONAL"), name)
        for core in ["CRM write - Sheets webhook", "Notify owner (webhook)",
                     "Build acknowledgement + slots", "CRM update - booked",
                     "Qualify - config driven"]:
            self.assertFalse(NODES[core].get("disabled"), core)

    def test_no_client_name_trace(self):
        text = json.dumps(WF)
        self.assertNotIn("Rajathi", text)
        self.assertNotIn("CopyCompels", text)

    def test_duplicate_branch_defined_and_wired(self):
        outs = WF["connections"]["New lead?"]["main"]
        self.assertEqual(outs[0][0]["node"], "Qualify - config driven")
        self.assertEqual(outs[1][0]["node"], "Duplicate or invalid - defined response")
        js = NODES["Validate + tenant duplicate check"]["parameters"]["jsCode"]
        self.assertIn("existing_lead_kept_no_second_reply_owner_told", js)
        self.assertIn("manual_review_never_messaged", js)

    def test_dedupe_is_tenant_scoped(self):
        js = NODES["Validate + tenant duplicate check"]["parameters"]["jsCode"]
        self.assertIn("seen.tenants[l.tenant_id]", js)
        self.assertIn("[l.tenant_id,norm", js)

    def test_qualification_config_driven_not_keyword(self):
        js = NODES["Qualify - config driven"]["parameters"]["jsCode"]
        self.assertIn("vertical_config", js)
        self.assertNotIn("50k", js)
        cfg_js = NODES["Config - verticals + env"]["parameters"]["jsCode"]
        for vertical in ["fitness_coach", "real_estate", "recruitment", "marketing_agency"]:
            self.assertIn(vertical, cfg_js)
        repo_cfg = json.loads((BASE / "config/verticals.json").read_text())["verticals"]
        self.assertEqual(set(repo_cfg),
                         {"fitness_coach", "real_estate", "recruitment", "marketing_agency"})

    def test_embedded_verticals_match_repo_config(self):
        # The workflow embeds a copy of config/verticals.json; drift between
        # the two would silently change scoring per channel.
        import re
        js = NODES["Config - verticals + env"]["parameters"]["jsCode"]
        embedded = json.loads(re.search(r"const VERTICALS=(\{.*?\});", js, re.S).group(1))
        repo = json.loads((BASE / "config/verticals.json").read_text())["verticals"]
        self.assertEqual(embedded, repo)

    def test_crm_write_retries_and_error_branch(self):
        crm = NODES["CRM write - Sheets webhook"]
        self.assertTrue(crm["retryOnFail"])
        self.assertEqual(crm["maxTries"], 3)
        outs = WF["connections"]["CRM write - Sheets webhook"]["main"]
        self.assertEqual(outs[1][0]["node"], "Error - lead state + owner alert payload")

    def test_all_connections_resolve(self):
        for src, conn in WF["connections"].items():
            self.assertIn(src, NODES)
            for outs in conn["main"]:
                for out in outs:
                    self.assertIn(out["node"], NODES)

    @unittest.skipUnless(shutil.which("node"), "node not available")
    def test_code_nodes_js_syntax(self):
        for n in WF["nodes"]:
            js = n["parameters"].get("jsCode")
            if not js:
                continue
            wrapped = "const $input={first:()=>({json:{}})};const $env={};"
            wrapped += "const $getWorkflowStaticData=()=>({});const $=()=>({first:()=>({json:{}})});"
            wrapped += "(function(){" + js + "})"
            checker = ("let s='';process.stdin.on('data',d=>s+=d)"
                       ".on('end',()=>{new Function(s);});")
            proc = subprocess.run(["node", "-e", checker],
                                  input=wrapped.encode(), capture_output=True)
            self.assertEqual(proc.returncode, 0,
                             f"{n['name']}: {proc.stderr.decode()[:300]}")


if __name__ == "__main__":
    unittest.main()

class TestAuditFixes(unittest.TestCase):
    def test_config_and_tests_exist(self):
        self.assertTrue((BASE / "config/verticals.json").exists())
        self.assertTrue((BASE / "tests/test_lead_engine.py").exists())

    def test_privacy_consent_and_verify(self):
        html = (BASE / "index.html").read_text()
        self.assertIn('name="consent"', html)
        self.assertIn("never sold", html)
        self.assertIn("action=verify", html)          # sheet write confirmation poll
        self.assertIn("idempotency_key", html)
        gs = (BASE / "google-sheet-webhook.gs").read_text()
        self.assertIn("p.action === 'verify'", gs)    # JSONP verify endpoint

    def test_node_count_matches_public_claims(self):
        self.assertEqual(len(WF["nodes"]), 30)
        html = (BASE / "index.html").read_text()
        self.assertIn("30 nodes", html)
        self.assertNotIn("18 nodes", html)
        readme = (BASE / "README.md").read_text()
        self.assertIn("30 nodes", readme)

    def test_followup_never_responds_to_webhook_twice(self):
        # Day-3 branch runs after the original webhook response; it must
        # end at an owner notify, not a second Respond to webhook.
        nxt = WF["connections"]["Follow-up gate - owner task only"]["main"][0][0]["node"]
        self.assertEqual(nxt, "Follow-up owner notify configured?")
        for src in ("Notify owner - follow-up task",
                    "Follow-up notify skipped - logged"):
            self.assertNotIn(src, WF["connections"])

    def test_respond_reads_pre_notify_fields_and_returns_lead_key(self):
        body = NODES["Respond to webhook"]["parameters"]["responseBody"]
        self.assertIn("$('Owner notify configured?')", body)
        self.assertIn("idempotency_key", body)
        self.assertIn("pipeline_state", body)

    def test_http_retries_wait_2s_and_send_sheet_secret(self):
        for name in ("CRM write - Sheets webhook", "CRM update - booked",
                     "Notify owner (webhook)", "Notify owner - follow-up task"):
            self.assertEqual(NODES[name].get("waitBetweenTries"), 2000, name)
        for name in ("CRM write - Sheets webhook", "CRM update - booked"):
            self.assertIn("LEAD_SHEET_SECRET",
                          NODES[name]["parameters"]["jsonBody"], name)

    def test_followup_gate_no_customer_autosend(self):
        w = json.loads((BASE / "lead-agent-v3.json").read_text())
        nxt = w["connections"]["Follow-up payload"]["main"][0][0]["node"]
        self.assertEqual(nxt, "Follow-up gate - owner task only")
        gate = [n for n in w["nodes"] if n["name"] == nxt][0]
        self.assertIn("customer_auto_send:false", gate["parameters"]["jsCode"])
