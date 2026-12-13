// Lumi for VS Code: "Ask Lumi to fix" on an error sends that diagnostic and the lines
// around it to Lumi's local Event API (127.0.0.1, modules/ide_bridge.py). Her proposed fix
// opens as a diff; nothing is written until you click Apply, and only if those lines are
// still what was sent. No network beyond 127.0.0.1, no files read by Lumi.
const vscode = require('vscode');
const http = require('http');

const SCHEME = 'lumi-fix';
const proposals = new Map();            // virtual doc path -> proposed text

function cfg() {
  const c = vscode.workspace.getConfiguration('lumi');
  return { port: c.get('port', 5057), ctx: c.get('contextLines', 12) };
}

function call(method, path, body) {
  return new Promise((resolve, reject) => {
    const data = body ? Buffer.from(JSON.stringify(body)) : null;
    const req = http.request({
      host: '127.0.0.1', port: cfg().port, path, method, timeout: 10000,
      headers: data ? { 'Content-Type': 'application/json', 'Content-Length': data.length } : {},
    }, (res) => {
      let buf = '';
      res.setEncoding('utf8');
      res.on('data', (c) => { buf += c; });
      res.on('end', () => {
        let j = {};
        try { j = JSON.parse(buf); } catch (_) { /* not JSON */ }
        if (res.statusCode !== 200 || !j.ok) reject(new Error(j.error || `Lumi answered ${res.statusCode}`));
        else resolve(j.item);
      });
    });
    req.on('timeout', () => req.destroy(new Error('Lumi did not answer')));
    req.on('error', (e) => reject(e.code === 'ECONNREFUSED' ? new Error('Lumi is not running') : e));
    if (data) req.write(data);
    req.end();
  });
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const SEVERITY = ['error', 'warning', 'info', 'hint'];

async function askLumi(doc, diag) {
  const { ctx } = cfg();
  const line = diag.range.start.line;
  const start = Math.max(0, line - ctx);
  const end = Math.min(doc.lineCount - 1, diag.range.end.line + ctx);
  const range = new vscode.Range(start, 0, end, doc.lineAt(end).text.length);
  const snippet = doc.getText(range);
  const code = typeof diag.code === 'object' && diag.code ? diag.code.value : diag.code;

  const fix = await vscode.window.withProgress({
    location: vscode.ProgressLocation.Notification, title: 'Lumi is looking at it…', cancellable: true,
  }, async (_p, token) => {
    const job = await call('POST', '/ide/diagnostic', {
      file: doc.fileName, language: doc.languageId, message: diag.message,
      severity: SEVERITY[diag.severity] || 'error', source: diag.source || '', code: code == null ? '' : String(code),
      line, start_line: start, snippet,
    });
    for (let i = 0; i < 120 && !token.isCancellationRequested; i++) {
      await sleep(1500);
      const r = await call('GET', `/ide/fix/${job.id}`);
      if (r.status !== 'pending') return r;
    }
    return null;
  });
  if (!fix) return;
  if (fix.status === 'failed') { vscode.window.showWarningMessage(`Lumi couldn't finish: ${fix.error || 'unknown error'}`); return; }
  if (!fix.replacement) { vscode.window.showInformationMessage(`Lumi: ${fix.explanation}`); return; }

  const proposed = doc.getText(new vscode.Range(0, 0, start, 0)) + fix.replacement +
    doc.getText(new vscode.Range(range.end, doc.lineAt(doc.lineCount - 1).range.end));
  const key = `/${Date.now()}/${doc.fileName.split(/[\\/]/).pop()}`;
  proposals.set(key, proposed);
  const right = vscode.Uri.from({ scheme: SCHEME, path: key });
  await vscode.commands.executeCommand('vscode.diff', doc.uri, right, `Lumi's fix ↔ ${key.split('/').pop()}`, { preview: true });

  const pick = await vscode.window.showInformationMessage(`Lumi: ${fix.explanation}`, 'Apply', 'Dismiss');
  proposals.delete(key);
  if (pick !== 'Apply') return;
  if (doc.isClosed || doc.getText(range) !== snippet) {
    vscode.window.showWarningMessage('Those lines changed since you asked, so Lumi\'s fix was not applied.');
    return;
  }
  const edit = new vscode.WorkspaceEdit();
  edit.replace(doc.uri, range, fix.replacement);
  if (await vscode.workspace.applyEdit(edit)) vscode.window.setStatusBarMessage('Lumi\'s fix applied', 4000);
}

function run(doc, diag) {
  askLumi(doc, diag).catch((e) => vscode.window.showWarningMessage(`Lumi: ${e.message}`));
}

class Actions {
  provideCodeActions(doc, _range, context) {
    return context.diagnostics
      .filter((d) => d.severity <= vscode.DiagnosticSeverity.Warning)
      .slice(0, 3)
      .map((d) => {
        const a = new vscode.CodeAction('Ask Lumi to fix', vscode.CodeActionKind.QuickFix);
        a.diagnostics = [d];
        a.command = { command: 'lumi.fixDiagnostic', title: 'Ask Lumi to fix', arguments: [doc.uri, d] };
        return a;
      });
  }
}

function activate(context) {
  context.subscriptions.push(
    vscode.workspace.registerTextDocumentContentProvider(SCHEME, {
      provideTextDocumentContent: (uri) => proposals.get(uri.path) || '',
    }),
    vscode.languages.registerCodeActionsProvider({ scheme: 'file' }, new Actions(),
      { providedCodeActionKinds: [vscode.CodeActionKind.QuickFix] }),
    vscode.commands.registerCommand('lumi.fixDiagnostic', async (uri, diag) => {
      run(await vscode.workspace.openTextDocument(uri), diag);
    }),
    vscode.commands.registerCommand('lumi.fixAtCursor', () => {
      const ed = vscode.window.activeTextEditor;
      if (!ed) return;
      const diags = vscode.languages.getDiagnostics(ed.document.uri)
        .filter((d) => d.severity <= vscode.DiagnosticSeverity.Warning);
      if (!diags.length) { vscode.window.showInformationMessage('No errors or warnings in this file.'); return; }
      const pos = ed.selection.active;
      const near = diags.find((d) => d.range.contains(pos)) ||
        diags.sort((a, b) => Math.abs(a.range.start.line - pos.line) - Math.abs(b.range.start.line - pos.line))[0];
      run(ed.document, near);
    }),
  );
}

function deactivate() {}

module.exports = { activate, deactivate };
