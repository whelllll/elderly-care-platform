// 无浏览器的适配器测试；不把这些用例当作页面或数据库联调。
const {
  test
} = require('node:test');
const assert = require('node:assert/strict');
require('../frontend/assets/js/m1-data.js');
test('筛选、分页、脱敏、空结果', async () => {
  const repo = M1Data.memory();
  const a = await repo.list({
    page: 1,
    page_size: 10,
    status: '正常'
  });
  const b = await repo.list({
    page: 2,
    page_size: 10,
    status: '正常'
  });
  assert.equal(a.total, 34);
  assert.equal(a.items.length, 10);
  assert.notEqual(a.items[0].elder_id, b.items[0].elder_id);
  assert.match(a.items[0].id_card_no, /\*/);
  assert.equal(a.items[0].address, undefined);
  assert.equal((await repo.list({
    page: 1,
    page_size: 10,
    keyword: '不存在'
  })).total, 0);
});
test('新增、重复阻断、编辑保留档案状态、仓库独立', async () => {
  const repo = M1Data.memory();
  const original = await repo.detail(2035);
  await repo.save(2035, {
    elder_name: '变更姓名'
  });
  assert.equal((await repo.detail(2035)).archive_status, '注销');
  const e = await repo.save(null, {
    elder_name: '新档案',
    id_card_no: '11010119400101999X'
  });
  assert.equal(e.archive_status, '正常');
  await assert.rejects(repo.save(null, {
    id_card_no: e.id_card_no
  }));
  assert.equal((await M1Data.memory().detail(2035)).elder_name, original.elder_name);
});
test('真实模式不回退Mock且发送实际主键和JSON', async () => {
  assert.throws(() => M1Data.remote().list({
    page: 1
  }));
  const calls = [];
  await M1Data.remote(async (...args) => calls.push(args)).save(987, {
    elder_name: '张'
  });
  assert.equal(calls[0][0], '/api/m1/elders/987');
  assert.equal(calls[0][1].method, 'PUT');
  assert.equal(JSON.parse(calls[0][1].body).elder_name, '张');
});
