// The ISA check in the study: what only the engineer knows is written once, and the effectiveness step gives no verdict on unknown figures.
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1500, height: 950 } }), errs = [], bad = [];
  p.on('pageerror', e => errs.push(String(e)));
  const ok = (n, c, x) => { console.log(c ? 'ok  ' : 'FAIL', n, x === undefined ? '' : x); if (!c) bad.push(n) }, wait = t => p.waitForTimeout(t), ev = (f, a) => p.evaluate(f, a);
  const shot = async n => { if (process.env.SHOT) await p.screenshot({ path: process.env.SHOT + '/isa_' + n + '.png' }) };
  p.setDefaultTimeout(9000); await p.goto(process.argv[2]); await p.waitForFunction(() => P !== null && REF.applications);
  await ev(() => otherStudy('/study/demo')); await p.waitForFunction(() => P.zones.length && (D.isa || []).length); await wait(800);
  await ev(() => jump('just', 'isa')); await p.waitForSelector('#ju_isa[open] .isar'); await wait(500); await shot('just');
  const n = await ev(() => document.querySelectorAll('#ju_isa .isar').length); ok('the check lists its points', n > 8, n);
  const st = k => ev(k => (D.isa.find(r => r.key === k) || {}).state, k);
  ok('the risk criteria are asked for', await st('calibration') === 'open');
  await p.fill('[data-f="isa.calibration"]', 'Company procedure 7'); await p.press('[data-f="isa.calibration"]', 'Tab'); await p.waitForFunction(() => (D.isa.find(r => r.key === 'calibration') || {}).state === 'ok');
  ok('an answer closes the point', await ev(() => P.isa.calibration) === 'Company procedure 7');
  await ev(() => go('eff')); await wait(300); await p.click('#ef_w [data-act=add]'); await wait(1500); await shot('eff');
  const id = await ev(() => WSX.eff.id); const res = () => ev(() => WSX.eff.res[WSX.eff.id]);
  let r = await res(); ok('a new case is calculated', !!r, r && [r.result, r.coverage_from]);
  ok('what is missing is listed', await ev(() => document.querySelectorAll('#ef_todo li').length) === r.todo.length && r.todo.length > 3);
  await ev(() => { const c = P.effectiveness.find(c => c.id === WSX.eff.id); mark(); c.use_mapping_coverage = false; c.coverage = .95; commit({ render: false }); WSX.eff.update(); WSX.eff.calc() }); await wait(1200);
  r = await res(); ok('a typed coverage without a source gets no verdict', r.result === 'OPEN' && r.coverage_from === 'typed', r.result);
  ok('more than the mapping shows is marked', r.mapped >= .95 || await ev(() => !!$('ef_over')), r.mapped);
  await p.fill('[data-f=coverage_ref]', 'CFD-7'); await p.press('[data-f=coverage_ref]', 'Tab'); await wait(1200);
  r = await res(); ok('with its source it does', r.result === 'PASS', [r.result, r.rrf]);
  await p.click('#ef_w details:has([data-f=t_allowed]) summary'); await p.fill('[data-f=t_detect]', '90'); await p.press('[data-f=t_detect]', 'Tab'); await wait(900); await p.fill('[data-f=t_allowed]', '60'); await p.press('[data-f=t_allowed]', 'Tab'); await wait(1200);
  r = await res(); ok('too late fails', r.result === 'FAIL' && r.response_s === 90, [r.result, r.response_s]);
  await p.click('#ef_w details:has([data-f=f_leak]) summary'); await p.fill('[data-f=f_leak]', '0.005'); await p.press('[data-f=f_leak]', 'Tab'); await wait(900); await p.fill('[data-f=f_ignition]', '0.3'); await p.press('[data-f=f_ignition]', 'Tab'); await wait(1200);
  r = await res(); ok('the frequency is built from its parts', Math.abs(r.unmitigated - .0015) < 1e-9, r.unmitigated); await shot('eff2');
  await ev(() => go('ranking')); await wait(500); ok('time to get out can be set', await ev(() => !!document.querySelector('#rk_r [data-f=escape]')));
  await ev(() => go('project')); await wait(400); ok('ambient temperature is on the first page', await ev(() => !!document.querySelector('[data-f="i.ambient_c"]'))); await shot('basis');
  const old = await st('cold'); await ev(() => { mark(); { const q = P.equipment[0]; Object.assign(q, { fluid: 'LNG', temp_c: -165, nbp_c: -161.5, flash_point_c: -188 }); ['fluid', 'temp_c', 'nbp_c', 'flash_point_c'].forEach(k => ownOf(q, k)) } commit({ render: false }) }); await wait(1500);
  ok('a cold liquid is named', old === 'na' && await st('cold') === 'ok');
  // scenarios: an answer belongs to the layout it was given for
  await ev(() => { mark(); P.philosophy.gas_method = 'scenario'; P.philosophy.action_mode = 'alarm_only'; commit({ render: false }) }); await ev(() => go('eff')); await wait(1200);
  const z = await ev(() => P.scenarios[0].zone_id), sc = () => ev(z => Object.values(WSX.eff.sc[z] || {}).map(x => x.state).join(), z);
  ok('answers of a file without a layout are not confirmed', (await sc()).includes('old'), await sc());
  await p.click(`[data-act=shold][data-z="${z}"]`); await p.waitForFunction(z => Object.values(WSX.eff.sc[z] || {}).every(x => x.state === 'ok'), z); ok('they still hold: confirmed', true);
  await shot('scen'); await ev(() => { mark(); P.detectors.push({ ...P.detectors.find(d => d.kind !== 'flame') || { kind: 'toxic', model: '', pan_deg: 0, tilt_deg: 0 }, id: uid(), tag: 'XX-9', zone_id: P.scenarios[0].zone_id, kind: 'toxic', x: P.zones.find(q => q.id === P.scenarios[0].zone_id).x0 + 1, y: P.zones.find(q => q.id === P.scenarios[0].zone_id).y0 + 1, z: 1.5 }); commit({ render: false }); WSX.eff.calc() }); await wait(1500);
  ok('a new detector puts them out of date', (await sc()).includes('old'), await sc());
  // typing while a slow calculation repaints the page: every digit stays where it was typed
  await p.route('**/study/effectiveness', async r => { await wait(500); await r.continue() }); await p.route('**/study/project', async r => { sent++; await wait(300); await r.continue() });
  let sent = 0; await ev(() => { if (!P.effectiveness.length) WSX.eff.add(); document.querySelectorAll('#ef_w details').forEach(d => d.open = true) }); const T = '#ef_w [data-f=t_allowed]', C = '#ef_w [data-f=consequence]', undo0 = await ev(() => UNDO.length);
  for (const v of ['1234', '567']) { await ev(() => WSX.eff.calc()); await p.click(T); await p.keyboard.press('Control+a'); await wait(900); for (const c of v) { await p.keyboard.type(c); await wait(260) } await p.keyboard.press('Tab'); await wait(200); ok('typed ' + v, await ev(() => P.effectiveness.find(c => c.id === WSX.eff.id).t_allowed) === +v, await ev(() => P.effectiveness.find(c => c.id === WSX.eff.id).t_allowed)) }
  sent = 0; await ev(() => WSX.eff.calc()); await p.click(C); await p.keyboard.press('Control+a'); await p.keyboard.type('Injury from a jet fire at the export pump', { delay: 60 }); await p.keyboard.press('Tab'); await wait(1500);
  ok('text is whole', await ev(() => P.effectiveness.find(c => c.id === WSX.eff.id).consequence) === 'Injury from a jet fire at the export pump'); ok('few requests', sent < 5, sent); ok('one undo step for each field', await ev(() => UNDO.length) - undo0 === 3, [undo0, await ev(() => UNDO.length)]);
  await wait(2000); await p.unroute('**/study/effectiveness'); await p.unroute('**/study/project');
  ok('scenario tiles do not say Detect3D', await ev(() => { const q = graded().find(q => q.g && q.g.source === 'Scenarios'); return !!q && !covTile(q).includes('Detect3D') }));
  // auto study: Cancel can be seen, and brings everything back
  await p.route('**/api/state', r => r.fulfill({ status: 200, contentType: 'application/json', body: '{"open":true,"items":[],"info":{}}' }));
  await p.route('**/study/auto_cad', async r => { await wait(1500); await r.fulfill({ status: 200, contentType: 'application/json', body: '{"cancelled":true}' }) });
  const all = () => ev(() => JSON.stringify([P.philosophy, P.zones, UNDO.length])), was = await all(); ev(() => { autoCadDlg() }); await p.waitForSelector('.modal .btn.pri');
  await p.click('.modal [data-f=toxic]').catch(() => {}); await p.click('.modal .btn.pri'); await p.waitForSelector('.toast.busy'); await wait(700);
  ok('a long step is visible', await ev(() => { const r = document.querySelector('.toast.busy').getBoundingClientRect(); return r.width > 100 && r.height > 20 })); await wait(2500); ok('cancel brings everything back', await all() === was);
  ok('no page errors', !errs.length, errs.join(' | ')); console.log(bad.length ? 'FAILED: ' + bad.join('; ') : 'ALL OK'); await b.close(); process.exit(bad.length ? 1 : 0);
})().catch(e => { console.log('CRASH', e); process.exit(2) });
