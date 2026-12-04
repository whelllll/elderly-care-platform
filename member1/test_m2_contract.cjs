const {
  test
} = require('node:test');
const assert = require('node:assert/strict');
require('../frontend/assets/js/m2-contract.js');
const dto = () => ({
  order_id: 1024,
  elder_id: 11,
  service_id: 12,
  elder_name: '合成老人',
  service_name: '上门做饭',
  appointment_time: '2030-01-05T09:00:00',
  total_amount: '68.00',
  order_status: '服务中',
  remark: '独立订单备注'
});

test('真实列表只发送已确认的分页与订单状态', () => {
  const url = new URL(M2Contract.listPath({
    page: 3,
    page_size: 10,
    order_status: '待服务',
    keyword: '不能发送',
    org_id: 999,
    status: '错误别名'
  }), 'http://test.local');
  assert.equal(url.pathname, '/api/m2/orders');
  assert.deepEqual([...url.searchParams.keys()], ['page', 'page_size', 'order_status']);
  assert.equal(url.searchParams.get('order_status'), '待服务');
});
test('空状态不发送，保持全部订单语义', () => {
  const url = new URL(M2Contract.listPath(), 'http://test.local');
  assert.equal(url.searchParams.has('order_status'), false);
});
test('金额字符串只作显示，订单实际主键直接用作显示编号', () => {
  const row = M2Contract.normalizeOrder(dto());
  assert.equal(row.id, '1024');
  assert.equal(row.amount, 68);
  assert.equal(row.elder, '合成老人');
});
test('P1缺失或null明确暂未提供，不推断待分配或工时通过', () => {
  for (const extra of [{}, {
      caregiver_name: null,
      org_name: null,
      work_review_status: null
    }]) {
    const row = M2Contract.normalizeOrder({
      ...dto(),
      ...extra
    });
    assert.equal(row.caregiver, '暂未提供');
    assert.equal(row.org, '暂未提供');
    assert.equal(row.work_review_status, null);
  }
});
test('真实工时状态和订单备注保持独立', () => {
  const row = M2Contract.normalizeOrder({
    ...dto(),
    work_review_status: '驳回',
    caregiver_name: '护工甲',
    org_name: '合成机构'
  });
  assert.equal(row.work_review_status, '驳回');
  assert.equal(row.status, '服务中');
  assert.equal(row.remark, '独立订单备注');
});
test('缺失P0或非法金额拒绝，不制造姓名/0元假成功', () => {
  for (const invalid of [{
      elder_name: undefined
    }, {
      service_name: undefined
    }, {
      order_id: '1024'
    }, {
      total_amount: null
    }, {
      total_amount: 'bad'
    }]) {
    assert.throws(() => M2Contract.normalizeOrder({
      ...dto(),
      ...invalid
    }));
  }
});
