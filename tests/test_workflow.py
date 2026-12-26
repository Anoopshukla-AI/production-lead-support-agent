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

    def test_followup_gate_no_customer_autosend(self):
        w = json.loads((BASE / "lead-agent-v3.json").read_text())
        nxt = w["connections"]["Follow-up payload"]["main"][0][0]["node"]
        self.assertEqual(nxt, "Follow-up gate - owner task only")
        gate = [n for n in w["nodes"] if n["name"] == nxt][0]
        self.assertIn("customer_auto_send:false", gate["parameters"]["jsCode"])
