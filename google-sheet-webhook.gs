/**
 * Lead Agent -> Google Sheet (Leads tab)
 * Deploy as a Web app: Execute as Me, Who has access: Anyone.
 *
 * Columns A:P are the lead record. Q:S are reliability fields:
 * Q tenant_id, R idempotency_key, S captured_at_iso.
 *
 * Auth: set Script Properties WEBHOOK_SECRET + REQUIRE_AUTH=true for
 * server-to-server callers (n8n/Meta relay). The public demo form cannot
 * hold a secret, so it stays honeypot + validation + dedupe only; do not
 * point REQUIRE_AUTH at the public form or every form lead will fail.
 */
var SPREADSHEET_ID = 'REPLACE_WITH_YOUR_SHEET_ID';
var SHEET_NAME = 'Leads';
var LOG_SHEET_NAME = 'Webhook Log';

function doGet(e) {
  // JSONP verify: the public form posts no-cors and cannot read the POST
  // reply, so it polls this with its idempotency key to confirm the row
  // actually landed. Returns only found/not-found, never lead data.
  var p = (e && e.parameter) || {};
  if (p.action === 'verify') {
    var cb = String(p.callback || '').replace(/[^A-Za-z0-9_]/g, '').slice(0, 60);
    var key = clean_(p.key, 120);
    var found = false, row = 0;
    try {
      var sheet = SpreadsheetApp.openById(SPREADSHEET_ID).getSheetByName(SHEET_NAME);
      row = key && sheet ? findByIdempotencyKey_(sheet, key) : 0;
      found = row > 0;
    } catch (err) { found = false; }
    var body = JSON.stringify({ found: found, row: row });
    return ContentService.createTextOutput(cb ? cb + '(' + body + ')' : body)
      .setMimeType(cb ? ContentService.MimeType.JAVASCRIPT
                      : ContentService.MimeType.JSON);
  }
  return json_({ success: true, service: 'Lead Agent sheet webhook' });
}

function doPost(e) {
  var started = Date.now();
  try {
    var data = parseBody_(e);

    if (clean_(data._gotcha, 100)) return json_({ success: true }); // honeypot

    var props = PropertiesService.getScriptProperties();
    var secret = props.getProperty('WEBHOOK_SECRET');
    if (props.getProperty('REQUIRE_AUTH') === 'true') {
      if (!secret || clean_(data.auth_token, 200) !== secret) {
        log_('auth_rejected', '', Date.now() - started);
        return json_({ success: false, message: 'Unauthorized' });
      }
    }

    // Booking/status update path (n8n booking webhook). Tenant must match
    // the row's tenant (column Q) or the update is refused: one tenant can
    // never change another tenant's lead.
    if (clean_(data.action, 40) === 'update_status') {
      var updTenant = clean_(data.tenant_id, 80);
      var updKey = clean_(data.idempotency_key, 120);
      var updStatus = clean_(data.status, 40);
      var allowed = ['New', 'Contacted', 'Booked', 'Won', 'Lost'];
      if (!updTenant || !updKey || allowed.indexOf(updStatus) < 0) {
        return json_({ success: false, message: 'Bad update_status request' });
      }
      var updLock = LockService.getScriptLock();
      updLock.waitLock(10000);
      try {
        var updSheet = SpreadsheetApp.openById(SPREADSHEET_ID).getSheetByName(SHEET_NAME);
        var updRow = findByIdempotencyKey_(updSheet, updKey);
        if (!updRow) return json_({ success: false, message: 'Lead not found' });
        var rowTenant = String(updSheet.getRange(updRow, 17).getValue() || '');
        if (rowTenant !== updTenant) {
          log_('tenant_mismatch_update_refused', updTenant, Date.now() - started);
          return json_({ success: false, message: 'Tenant mismatch' });
        }
        updSheet.getRange(updRow, 10).setValue(updStatus); // J Status
        updSheet.getRange(updRow, 11).setValue(safeCell_(clean_(data.next_action, 200))); // K
        updSheet.getRange(updRow, 16).setValue( // P Last update
          Utilities.formatDate(new Date(), 'Asia/Kolkata', 'yyyy-MM-dd HH:mm:ss') + ' IST');
        log_('status_updated_' + updStatus, updTenant, Date.now() - started);
        return json_({ success: true, row: updRow, status: updStatus });
      } finally {
        updLock.releaseLock();
      }
    }

    var name = clean_(data.name, 120);
    var contact = clean_(data.contact, 160);
    var business = clean_(data.business, 200);
    var volume = clean_(data.volume, 80);
    var note = clean_(data.note, 2000);
    var source = clean_(data.source || 'lead-agent demo', 120);
    var demoScore = clean_(data.demo_score, 80);
    var demoReasons = clean_(data.demo_reasons, 1000);
    var tenantId = clean_(data.tenant_id || 'build-automations', 80);
    var idempotencyKey = clean_(data.idempotency_key, 120) ||
      dedupeKey_(tenantId, contact, source);

    if (!name || !contact || !business || !volume) {
      return json_({ success: false, message: 'Missing required lead fields' });
    }
    if (!looksLikeContact_(contact)) {
      return json_({ success: false, message: 'Contact does not look reachable' });
    }

    // Lock covers dedupe-check + append together, so two concurrent posts
    // for the same person cannot both create a row.
    var lock = LockService.getScriptLock();
    lock.waitLock(10000);
    try {
      var sheet = SpreadsheetApp.openById(SPREADSHEET_ID).getSheetByName(SHEET_NAME);
      if (!sheet) throw new Error('Leads sheet not found');

      var existingRow = findByIdempotencyKey_(sheet, idempotencyKey);
      if (existingRow) {
        log_('duplicate_suppressed', tenantId, Date.now() - started);
        return json_({ success: true, duplicate: true, row: existingRow });
      }

      var now = new Date();
      var timestamp = Utilities.formatDate(now, 'Asia/Kolkata',
        'yyyy-MM-dd HH:mm:ss') + ' IST';
      var score = parseFloat(demoScore);
      var category = (!isNaN(score) && score >= 70) ? 'Hot'
        : (!isNaN(score) && score >= 40) ? 'Warm'
        : (!isNaN(score)) ? 'Cold' : 'Warm';
      var dueHours = category === 'Hot' ? 4 : category === 'Warm' ? 24 : 72;
      var due = Utilities.formatDate(
        new Date(now.getTime() + dueHours * 3600 * 1000),
        'Asia/Kolkata', 'yyyy-MM-dd HH:mm') + ' IST';

      sheet.appendRow([
        timestamp, safeCell_(name), safeCell_(contact), safeCell_(business),
        safeCell_(volume), safeCell_(note), safeCell_(source),
        safeCell_(demoScore), safeCell_(demoReasons), 'New',
        'Reply within 24 hours', category, 'Anoop',
        'On-page ack at capture; email ack queued - approval needed',
        due, timestamp, safeCell_(tenantId), idempotencyKey, now.toISOString()
      ]);
      var row = sheet.getLastRow();
      log_('lead_written', tenantId, Date.now() - started);
      // CRM write confirmation for server callers that can read the reply.
      // The browser form posts no-cors and cannot read this; its proof is
      // the row itself plus the FlowForm email.
      return json_({ success: true, duplicate: false, row: row, category: category });
    } finally {
      lock.releaseLock();
    }
  } catch (err) {
    log_('error: ' + String(err && err.message || err), '', Date.now() - started);
    return json_({ success: false, message: String(err && err.message || err) });
  }
}

function dedupeKey_(tenantId, contact, source) {
  var normalized = contact.indexOf('@') >= 0
    ? contact.toLowerCase()
    : contact.replace(/\D/g, '').slice(-10);
  var bucket = Math.floor(Date.now() / (30 * 86400 * 1000));
  var raw = tenantId + '|' + normalized + '|' + source.toLowerCase() + '|' + bucket;
  var digest = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, raw);
  return digest.map(function (b) {
    return ('0' + (b & 0xff).toString(16)).slice(-2);
  }).join('').slice(0, 32);
}

function findByIdempotencyKey_(sheet, key) {
  var last = sheet.getLastRow();
  if (last < 2) return 0;
  var keys = sheet.getRange(2, 18, last - 1, 1).getValues(); // column R
  for (var i = 0; i < keys.length; i++) {
    if (keys[i][0] === key) return i + 2;
  }
  return 0;
}

function log_(event, tenantId, ms) {
  try {
    var book = SpreadsheetApp.openById(SPREADSHEET_ID);
    var log = book.getSheetByName(LOG_SHEET_NAME) || book.insertSheet(LOG_SHEET_NAME);
    if (log.getLastRow() === 0) log.appendRow(['Timestamp (IST)', 'Event', 'Tenant', 'Ms']);
    log.appendRow([
      Utilities.formatDate(new Date(), 'Asia/Kolkata', 'yyyy-MM-dd HH:mm:ss') + ' IST',
      event, tenantId, ms
    ]);
  } catch (err) {
    Logger.log(event + ' (log sheet failed: ' + err + ')');
  }
}

function parseBody_(e) {
  if (e && e.postData && e.postData.contents) {
    try { return JSON.parse(e.postData.contents); } catch (err) { /* form params */ }
  }
  return (e && e.parameter) || {};
}

function clean_(value, maxLength) {
  return String(value == null ? '' : value).trim().slice(0, maxLength);
}

function looksLikeContact_(contact) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(contact) ||
    contact.replace(/\D/g, '').length >= 10;
}

function safeCell_(value) {
  var text = String(value == null ? '' : value);
  return /^[=+\-@]/.test(text) ? "'" + text : text;
}

function json_(payload) {
  return ContentService.createTextOutput(JSON.stringify(payload))
    .setMimeType(ContentService.MimeType.JSON);
}
