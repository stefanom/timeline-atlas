// Screenshot a view of a built page in headless Chrome, over the DevTools protocol. No packages needed; macOS paths.
//   node tools/shot.mjs out.png '#tab=trips' [width height] [--dark] [--eval 'js'] [--page other.html]
// It opens sample-atlas.html (the made-up traveller) unless --page says otherwise, so a screenshot taken
// without thinking never shows your own history. Use "-" as the file name to skip the screenshot.
import { spawn } from 'node:child_process';
import { writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

const args = process.argv.slice(2);
const dark = args.includes('--dark');
const ei = args.indexOf('--eval'), pi = args.indexOf('--page');
const evalJs = ei >= 0 ? args[ei + 1] : null;
const page = pi >= 0 ? args[pi + 1] : new URL('../sample-atlas.html', import.meta.url).pathname;
const pos = args.filter((a, i) => !a.startsWith('--') && !(ei >= 0 && i === ei + 1) && !(pi >= 0 && i === pi + 1));
const [out, hash = '', w = '1440', hgt = '900'] = pos;
const port = 9300 + Math.floor(Math.random() * 500);
const profile = mkdtempSync(join(tmpdir(), 'ta-chrome-'));
const chrome = spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', ['--headless=new', '--disable-gpu', '--no-first-run', '--hide-scrollbars',
  // Extensions that Chrome installs into every new profile can open a sign-in tab a few seconds after launch.
  // That tab takes the foreground, the page under test becomes hidden and gets no animation frames,
  // and the map stops drawing: screenshots then show an empty map. So: no extensions in this throwaway profile.
  '--disable-extensions',
  '--user-data-dir=' + profile, '--remote-debugging-port=' + port, '--window-size=' + w + ',' + hgt, 'about:blank'], { stdio: 'ignore' });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let target;
for (let i = 0; i < 50 && !target; i++) { await sleep(200); try { target = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find((t) => t.type === 'page'); } catch (e) { /* not up yet */ } }
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => { ws.onopen = r; });
let id = 0; const waiting = new Map(); const logs = [];
ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && waiting.has(d.id)) { waiting.get(d.id)(d); waiting.delete(d.id); }
  else if (d.method === 'Runtime.exceptionThrown') logs.push('EXCEPTION ' + (d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text));
  else if (d.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(d.params.type)) logs.push(d.params.type + ' ' + d.params.args.map((a) => a.value ?? a.description).join(' ')); };
const send = (method, params = {}) => new Promise((r) => { const i = ++id; waiting.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (expr) => { const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true }); return r.result?.exceptionDetails ? 'EVAL ERROR ' + JSON.stringify(r.result.exceptionDetails.exception?.description) : r.result?.result?.value; };
await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: +w, height: +hgt, deviceScaleFactor: 2, mobile: false });
await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: dark ? 'dark' : 'light' }] });
await send('Page.navigate', { url: 'file://' + resolve(page) + hash });
for (let i = 0; i < 100; i++) { await sleep(150); if (await ev('!!(window.__atlas && window.__atlas.ready)')) break; }
await sleep(1800);
if (evalJs) { console.log('eval ->', JSON.stringify(await ev(evalJs))); await sleep(1500); }
const shot = await send('Page.captureScreenshot', { format: 'png' });
if (out && out !== '-') writeFileSync(out, Buffer.from(shot.result.data, 'base64'));
console.log('title:', await ev('document.title'), '| panel:', (await ev('document.getElementById("panel").innerText.slice(0, 400)') || '').replace(/\n+/g, ' / '));
if (logs.length) console.log('LOGS:\n' + logs.slice(0, 12).join('\n'));
ws.close();
await new Promise((r) => { chrome.once('exit', r); chrome.kill(); setTimeout(r, 3000); });
try { rmSync(profile, { recursive: true, force: true }); } catch (e) { /* Chrome may still hold a file */ }
process.exit(0);
