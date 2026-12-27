"""P0 execution tests: duplicate, invalid contact, CRM failure.

These RUN the actual n8n code-node JS and the Apps Script webhook JS in
node with mocked n8n/Apps Script globals - they are not string checks.
CRM HTTP failure (network/5xx after 3 retries) cannot run without n8n,
so that branch is asserted structurally: retry config + error output
wired to the owner-alert node.
"""
import json
import pathlib
import shutil
import subprocess
import unittest

BASE = pathlib.Path(__file__).parent.parent
WF = json.loads((BASE / "lead-agent-v3.json").read_text())
NODES = {n["name"]: n for n in WF["nodes"]}

HARNESS = r"""
const fs=require('fs');
const wf=JSON.parse(fs.readFileSync(process.argv[1],'utf8'));
const nodes={}; wf.nodes.forEach(n=>nodes[n.name]=n);
const staticData={};
let prevQualify=null;
function run(name,input,env){
  const js=nodes[name].parameters.jsCode;
  const $input={first:()=>({json:input})};
  const $env=env||{};
  const $getWorkflowStaticData=()=>staticData;
  const $=(n)=>({first:()=>({json:prevQualify})});
  return new Function('$input','$env','$getWorkflowStaticData','$',
    js)($input,$env,$getWorkflowStaticData,$)[0].json;
}
function intake(body){
  let l=run('Normalize + tenant + source tag',{body});
  l=run('Config - verticals + env',l);
  l=run('Validate + tenant duplicate check',l);
  if(l.status!=='new_lead') return run('Duplicate or invalid - defined response',l);
  l=run('Qualify - config driven',l);
  prevQualify=l;
  return l;
}
const out={};
const hot={tenant_id:'acme',name:'Test Lead',contact:'+91 98765 43210',
  business:'gym',volume:'50',source:'form',
  answers:{goal:'calls',budget:'over_50k_inr',timeline:'this_week'}};
out.first=intake(hot);
out.duplicate=intake(hot);                                   // same tenant/contact/source
out.other_tenant=intake({...hot,tenant_id:'other-co'});      // tenant isolation
out.other_source=intake({...hot,source:'instagram'});        // different channel = new
out.invalid_short=intake({...hot,contact:'12345'});
out.invalid_email=intake({...hot,contact:'not-an-email@'});
out.invalid_empty=intake({...hot,contact:''});
out.invalid_then_valid=intake({...hot,contact:'abc'});       // invalid must not poison dedupe
out.valid_after_invalid=intake({...hot,contact:'abc@example.com'});
out.valid_email_again=intake({...hot,contact:'ABC@example.com'}); // case-insensitive dup
out.too_many_digits=intake({...hot,contact:'+91 98765 43210 99999'}); // >15 digits
out.unknown_answers=intake({...hot,contact:'fresh@example.com',answers:{nonsense:'x'}});
let envLead=run('Normalize + tenant + source tag',
  {body:{...hot,tenant_id:'spoofed'}},{LEAD_TENANT_ID:'real-tenant',LEAD_VERTICAL:'recruitment'});
out.env_tenant_wins={tenant_id:envLead.tenant_id,vertical:envLead.vertical,
  pipeline_state:envLead.pipeline_state};
// CRM confirmation paths (prevQualify = last qualified lead)
out.crm_ok=run('CRM write confirmed?',{success:true,row:7,category:'Hot',duplicate:false});
out.crm_dup=run('CRM write confirmed?',{success:true,row:7,category:'Hot',duplicate:true});
try{ run('CRM write confirmed?',{success:false,message:'Sheet not found'});
     out.crm_rejected='NO_THROW'; }
catch(e){ out.crm_rejected=String(e.message); }
out.crm_error_node=run('Error - lead state + owner alert payload',{});
console.log(JSON.stringify(out));
"""

GS_HARNESS = r"""
// Run google-sheet-webhook.gs doPost/doGet with mocked Apps Script globals.
const fs=require('fs');
let rows=[['Timestamp','Name']];       // header + appended rows (arrays)
let logRows=[];
function makeSheet(store){return{
  appendRow:r=>store.push(r),
  getLastRow:()=>store.length,
  getRange:(r,c,n,cols)=>({getValues:()=>store.slice(r-1,r-1+n)
                        .map(x=>x.slice(c-1,c-1+(cols||1))),
                      getValue:()=>store[r-1][c-1],
                      setValue:v=>{store[r-1][c-1]=v;}}),
};}
global.SpreadsheetApp={openById:()=>({
  getSheetByName:n=>n==='Leads'?makeSheet(rows):(logRows.length?makeSheet(logRows):null),
  insertSheet:()=>makeSheet(logRows)})};
global.LockService={getScriptLock:()=>({waitLock:()=>{},releaseLock:()=>{}})};
global.PropertiesService={getScriptProperties:()=>({getProperty:k=>k==='WEBHOOK_SECRET'?'test-secret':null})};
global.Utilities={formatDate:()=>'2026-12-27 04:00:00',
  computeDigest:(a,s)=>[...Buffer.from(s)].slice(0,16),
  DigestAlgorithm:{SHA_256:'sha'}};
global.ContentService={createTextOutput:t=>({setMimeType:()=>({text:t})}),
  MimeType:{JSON:'json',JAVASCRIPT:'js'}};
global.Logger={log:()=>{}};
eval(fs.readFileSync(process.argv[1],'utf8').replace(
  "REPLACE_WITH_YOUR_SHEET_ID","TEST_SHEET"));
const post=d=>JSON.parse(doPost({postData:{contents:JSON.stringify(d)}}).text);
const lead={name:'Test',contact:'test@example.com',business:'gym',volume:'50',
  source:'form',demo_score:'90',tenant_id:'acme',idempotency_key:'key-1'};
const out={};
out.first=post(lead);
out.duplicate=post(lead);                       // same idempotency key
out.rows_after_dup=rows.length;
out.invalid=post({...lead,contact:'abc',idempotency_key:'key-2'});
out.missing=post({...lead,name:'',idempotency_key:'key-3'});
out.honeypot=post({...lead,_gotcha:'bot',idempotency_key:'key-4'});
out.rows_final=rows.length;
out.verify_found=JSON.parse(doGet({parameter:{action:'verify',key:'key-1'}}).text);
out.verify_missing=JSON.parse(doGet({parameter:{action:'verify',key:'nope'}}).text);
out.contact_dup_fresh_key=post({...lead,idempotency_key:'key-99'}); // same person, new key
out.rows_after_contact_dup=rows.length;
out.other_tenant_same_contact=post({...lead,tenant_id:'other',idempotency_key:'key-100'});
out.rows_after_other_tenant=rows.length;
out.too_many_digits=post({...lead,contact:'+91 98765 43210 99999',idempotency_key:'key-101'});
out.update_no_token=post({action:'update_status',tenant_id:'acme',
  idempotency_key:'key-1',status:'Booked'});
out.tenant_mismatch=post({action:'update_status',tenant_id:'evil',
  idempotency_key:'key-1',status:'Booked',auth_token:'test-secret'});
out.status_update=post({action:'update_status',tenant_id:'acme',
  idempotency_key:'key-1',status:'Booked',next_action:'Call',auth_token:'test-secret'});
console.log(JSON.stringify(out));
"""


def run_node(script, arg):
    proc = subprocess.run(["node", "-e", script, str(arg)],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr[:2000]
    return json.loads(proc.stdout)


@unittest.skipUnless(shutil.which("node"), "node not available")
class P0WorkflowPaths(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = run_node(HARNESS, BASE / "lead-agent-v3.json")

    def test_new_hot_lead_qualifies(self):
        self.assertEqual(self.r["first"]["status"], "new_lead")
        self.assertEqual(self.r["first"]["segment"], "HOT")
        self.assertEqual(self.r["first"]["score"], 100)

    def test_duplicate_suppressed_no_second_reply(self):
        d = self.r["duplicate"]
        self.assertEqual(d["respond_status"], "duplicate_merged")
        self.assertEqual(d["respond_action"],
                         "existing_lead_kept_no_second_reply_owner_told")
        self.assertIn("Duplicate lead suppressed", d["owner_alert"])

    def test_duplicate_is_tenant_and_source_scoped(self):
        self.assertEqual(self.r["other_tenant"]["status"], "new_lead")
        self.assertEqual(self.r["other_source"]["status"], "new_lead")

    def test_invalid_contacts_manual_review_never_messaged(self):
        for key in ("invalid_short", "invalid_email", "invalid_empty"):
            self.assertEqual(self.r[key]["respond_status"], "invalid_contact", key)
            self.assertEqual(self.r[key]["respond_action"],
                             "manual_review_never_messaged", key)

    def test_invalid_does_not_poison_dedupe_and_email_case_insensitive(self):
        self.assertEqual(self.r["valid_after_invalid"]["status"], "new_lead")
        self.assertEqual(self.r["valid_email_again"]["respond_status"],
                         "duplicate_merged")

    def test_crm_success_and_duplicate_confirmation(self):
        self.assertEqual(self.r["crm_ok"]["crm_row"], 7)
        self.assertFalse(self.r["crm_ok"]["crm_duplicate"])
        self.assertTrue(self.r["crm_dup"]["crm_duplicate"])

    def test_crm_rejected_write_throws_to_error_output(self):
        self.assertIn("CRM write not confirmed", self.r["crm_rejected"])
        node = NODES["CRM write confirmed?"]
        self.assertEqual(node.get("onError"), "continueErrorOutput")
        outs = WF["connections"]["CRM write confirmed?"]["main"]
        self.assertEqual(outs[0][0]["node"], "Build acknowledgement + slots")
        self.assertEqual(outs[1][0]["node"],
                         "Error - lead state + owner alert payload")

    def test_too_many_digits_invalid_and_unknown_answers_ask_questions(self):
        self.assertEqual(self.r["too_many_digits"]["respond_status"], "invalid_contact")
        self.assertEqual(self.r["unknown_answers"]["next_action"],
                         "ask_qualification_questions")
        self.assertEqual(self.r["unknown_answers"]["pipeline_state"], "QUALIFIED")

    def test_env_tenant_and_vertical_win_over_body(self):
        self.assertEqual(self.r["env_tenant_wins"],
                         {"tenant_id": "real-tenant", "vertical": "recruitment",
                          "pipeline_state": "NEW"})

    def test_crm_http_failure_branch_retries_then_owner_alert(self):
        crm = NODES["CRM write - Sheets webhook"]
        self.assertTrue(crm["retryOnFail"])
        self.assertEqual(crm["maxTries"], 3)
        self.assertEqual(crm.get("onError"), "continueErrorOutput")
        outs = WF["connections"]["CRM write - Sheets webhook"]["main"]
        self.assertEqual(outs[1][0]["node"],
                         "Error - lead state + owner alert payload")
        err = self.r["crm_error_node"]
        self.assertEqual(err["respond_status"], "crm_write_failed_retry")
        self.assertIn("URGENT CRM write failed", err["owner_alert"])


@unittest.skipUnless(shutil.which("node"), "node not available")
class P0AppsScriptPaths(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = run_node(GS_HARNESS, BASE / "google-sheet-webhook.gs")

    def test_write_then_duplicate_same_key_one_row(self):
        self.assertTrue(self.r["first"]["success"])
        self.assertFalse(self.r["first"]["duplicate"])
        self.assertTrue(self.r["duplicate"]["duplicate"])
        self.assertEqual(self.r["rows_after_dup"], 2)  # header + 1 lead

    def test_invalid_missing_honeypot_write_nothing(self):
        self.assertFalse(self.r["invalid"]["success"])
        self.assertFalse(self.r["missing"]["success"])
        self.assertEqual(self.r["rows_final"], 2)

    def test_verify_endpoint_confirms_landed_row(self):
        self.assertTrue(self.r["verify_found"]["found"])
        self.assertFalse(self.r["verify_missing"]["found"])

    def test_status_update_tenant_isolation(self):
        self.assertFalse(self.r["tenant_mismatch"]["success"])
        self.assertTrue(self.r["status_update"]["success"])
        self.assertEqual(self.r["status_update"]["status"], "Booked")

    def test_same_contact_fresh_key_is_still_a_duplicate(self):
        self.assertTrue(self.r["contact_dup_fresh_key"]["duplicate"])
        self.assertEqual(self.r["rows_after_contact_dup"], 2)
        self.assertFalse(self.r["other_tenant_same_contact"]["duplicate"])
        self.assertEqual(self.r["rows_after_other_tenant"], 3)

    def test_status_update_requires_secret_token(self):
        self.assertFalse(self.r["update_no_token"]["success"])
        self.assertFalse(self.r["too_many_digits"]["success"])


if __name__ == "__main__":
    unittest.main()
