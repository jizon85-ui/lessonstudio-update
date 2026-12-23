// 자유 요청 수업(색칠 → 티셔츠에 붙이기 → 발표)과 큰 판 맞춤 시험.
// 실행: python3 tools/t_free.py app out.html && node tools/t_free.js out.html [그림 폴더]
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const file = path.resolve(process.argv[2]);
  const shots = process.argv[3];
  const b = await chromium.launch();
  const errs = [];
  let fail = 0;
  const ok = (c, m) => { if (!c) { fail++; console.log('FAIL', m); } else console.log('ok  ', m); };
  for (const [w, h] of [[1280, 800], [1920, 1080], [820, 1180]]) {
    const p = await b.newPage({ viewport: { width: w, height: h } });
    p.on('pageerror', e => errs.push(e.message));
    await p.goto('file://' + file);
    await p.waitForTimeout(500);
    const tag = w + 'x' + h + ' ';
    ok((await p.textContent('#phase')).trim() === '활동 1/3', tag + '단계 이름표가 활동 1/3');
    const m = await p.evaluate(() => {
      const s = document.querySelector('#work .scene').getBoundingClientRect();
      const st = document.getElementById('stage');
      return { w: s.width, h: s.height, sw: st.clientWidth, sh: st.clientHeight, over: st.scrollHeight - st.clientHeight };
    });
    const land = w > h;
    ok(m.over <= 1, tag + '넘치지 않음');
    ok(land ? m.h >= m.sh * 0.9 : m.w >= m.sw * 0.6, tag + '색칠 도안이 화면을 채움 ' + Math.round(m.w) + 'x' + Math.round(m.h) + ' / ' + m.sw + 'x' + m.sh);
    // 아직 색칠하지 않고 다음 단계로 가면 안내가 나온다
    await p.click('#next'); await p.waitForTimeout(300);
    await p.click('#work button[aria-label="티셔츠"]'); await p.waitForTimeout(200);
    ok((await p.textContent('#fb')).includes('먼저'), tag + '작품이 없으면 먼저 색칠하라고 알림');
    await p.click('#prev'); await p.waitForTimeout(300);
    // 색칠하고 끝내기
    const box = await p.locator('#work canvas.paint').boundingBox();
    for (let row = 0; row < 6; row++) {
      const y = box.y + box.height * (0.3 + 0.07 * row);
      await p.mouse.move(box.x + box.width * 0.25, y);
      await p.mouse.down();
      for (let i = 1; i <= 10; i++) await p.mouse.move(box.x + box.width * (0.25 + 0.05 * i), y);
      await p.mouse.up();
    }
    await p.click('text=다 칠했어요'); await p.waitForTimeout(300);
    ok(await p.$('#fb.ok') !== null, tag + '색칠 완료');
    if (shots && w === 1280) await p.screenshot({ path: path.join(shots, '자유요청_1_색칠.png') });
    await p.click('#next'); await p.waitForTimeout(300);
    await p.click('#work button[aria-label="티셔츠"]'); await p.waitForTimeout(300);
    const src = await p.evaluate(() => { const i = document.querySelector('#work .scene img[src^="data:image/png"]'); return i ? i.src.length : 0; });
    ok(src > 1000, tag + '색칠한 작품이 티셔츠에 붙음');
    if (shots && w === 1280) await p.screenshot({ path: path.join(shots, '자유요청_2_티셔츠.png') });
    await p.click('#next'); await p.waitForTimeout(300);
    ok(await p.$('#work .scene img[src^="data:image/png"]') !== null, tag + '발표 화면에 작품이 보임');
    await p.click('text=발표했어요'); await p.waitForTimeout(200);
    ok(await p.$('#fb.ok') !== null, tag + '발표 완료');
    if (shots && w === 1280) await p.screenshot({ path: path.join(shots, '자유요청_3_발표.png') });
    ok(await p.evaluate(() => document.getElementById('next').disabled), tag + '마지막 단계 뒤에 덧붙인 단계 없음');
    await p.close();
  }
  console.log('errors', errs);
  await b.close();
  process.exit(fail || errs.length ? 1 : 0);
})();
