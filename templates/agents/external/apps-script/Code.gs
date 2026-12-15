/**
 * Agent {{name}} (skill: {{skill}}). Google Apps Script skeleton.
 *
 * Copied by scaffold.py from templates/agents/external/apps-script/Code.gs;
 * the agent-builder fills in the TODOs. Install steps: external/INSTALL.md.
 *
 * It never sends, shares or deletes anything on its own. Whatever would need
 * the titular's approval becomes a draft or an inbox row (inboxManual_).
 * Nothing secret and no id is hard-coded: configuration is read from Script
 * Properties (Project Settings): CENTRAL_SHEET_ID, ASSISTANT_NAME.
 */

var AGENT = '{{name}}';
var SKILL = '{{skill}}';

function config_() {
  var p = PropertiesService.getScriptProperties();
  var cfg = {
    sheetId: p.getProperty('CENTRAL_SHEET_ID'),
    assistant: p.getProperty('ASSISTANT_NAME') || ''
  };
  if (!cfg.sheetId) {
    throw new Error('Set the Script Property CENTRAL_SHEET_ID (see external/INSTALL.md).');
  }
  return cfg;
}

/** Entry point of the time trigger. Nothing new: return without logging. */
function run() {
  var items = collect_();
  if (!items || items.length === 0) {
    return;
  }
  try {
    var result = process_(items) || {};
    logRun_('ok', result.summary || ('processed ' + items.length + ' item(s)'), items.length, result.link || '');
  } catch (err) {
    logRun_('error', 'failed: ' + err.message, items.length, '');
  }
}

/** TODO (builder): return the new items since the last run (an array). Keep a watermark in Script Properties. */
function collect_() {
  return [];
}

/** TODO (builder): the deterministic work. Return {summary: '...', link: ''}.
 *  Anything that needs approval: inboxManual_('ready-to-paste request'), or leave a draft. */
function process_(items) {
  return { summary: 'processed ' + items.length + ' item(s)', link: '' };
}

/** Append ONE row to the central Sheet `log` tab (columns of .claude/rules/data.md). */
function logRun_(status, summary, items, link) {
  var cfg = config_();
  var now = new Date();
  var taskId = SKILL + '-' + Utilities.formatDate(now, 'UTC', 'yyyyMMdd-HHmm') + '-' + AGENT;
  var tail = JSON.stringify({ agent: AGENT, items: items });
  SpreadsheetApp.openById(cfg.sheetId).getSheetByName('log').appendRow([
    Utilities.formatDate(now, 'UTC', "yyyy-MM-dd'T'HH:mm:ss'Z'"), // ts
    cfg.assistant,                                                // assistant
    SKILL,                                                        // skill
    taskId,                                                       // task_id
    'task',                                                       // trigger
    'none',                                                       // model
    'none',                                                       // effort
    status,                                                       // status: ok | partial | error
    summary + ' ' + tail,                                         // summary ends with the agent JSON
    link || '',                                                   // link
    false                                                         // pending_sync
  ]);
}

/** Append an inbox row the titular must act on: status manual, never an action taken here. */
function inboxManual_(request) {
  var cfg = config_();
  var ts = Utilities.formatDate(new Date(), 'UTC', "yyyy-MM-dd'T'HH:mm:ss'Z'");
  SpreadsheetApp.openById(cfg.sheetId).getSheetByName('inbox').appendRow([
    ts, 'task', request, SKILL, 'manual', ''  // ts, source, request, target_skill, status, result_link
  ]);
}

/** Run once from the editor to install the time-driven trigger. */
function installTrigger() {
  removeTrigger();
  // TODO (builder): the cadence from agent.yaml trigger.schedule, e.g. everyDays(1).atHour(9)
  ScriptApp.newTrigger('run').timeBased().everyDays(1).atHour(9).create();
}

/** Run from the editor to pause the agent: removes every trigger of run(). */
function removeTrigger() {
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'run') {
      ScriptApp.deleteTrigger(t);
    }
  });
}
