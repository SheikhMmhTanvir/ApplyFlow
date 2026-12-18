/**
 * ApplyFlow email relay: sends ApplyFlow's emails from this Gmail account.
 * Setup: docs/gmail-apps-script.md. The shared secret lives in Script Properties (key: SECRET),
 * never in this file.
 */
function doPost(e) {
  var out = function (obj) {
    return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
  };
  try {
    var expected = PropertiesService.getScriptProperties().getProperty('SECRET');
    var data = JSON.parse(e.postData.contents);
    if (!expected || data.secret !== expected) return out({ ok: false, error: 'unauthorized' });
    if (!data.to || !data.subject || !data.text) return out({ ok: false, error: 'missing fields' });
    if (MailApp.getRemainingDailyQuota() < 1) return out({ ok: false, error: 'daily quota used up' });
    MailApp.sendEmail({ to: data.to, subject: data.subject, body: data.text, name: data.name || 'ApplyFlow' });
    return out({ ok: true });
  } catch (err) {
    return out({ ok: false, error: String(err).slice(0, 200) });
  }
}

/** Run once from the editor to grant Gmail permission and check the quota. */
function checkSetup() {
  Logger.log('Emails left today: ' + MailApp.getRemainingDailyQuota());
}
