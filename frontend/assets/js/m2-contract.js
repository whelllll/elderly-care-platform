/* M2第一阶段DTO边界；公共请求函数负责认证、响应解包及HTTP错误。 */
(function(root) {
  const base = '/api/m2';

  function listPath({
    page = 1,
    page_size = 10,
    order_status = ''
  } = {}) {
    const query = new URLSearchParams({
      page,
      page_size
    });
    if (order_status) query.set('order_status', order_status);
    return base + '/orders?' + query;
  }

  function normalizeOrder(order) {
    if (!order || !Number.isInteger(order.order_id) || order.order_id < 1 ||
      typeof order.elder_name !== 'string' || typeof order.service_name !== 'string' ||
      typeof order.appointment_time !== 'string' || typeof order.order_status !== 'string' ||
      order.total_amount == null || !Number.isFinite(Number(order.total_amount))) {
      throw Error('订单响应与已确认的第一阶段契约不一致，请核对接口字段');
    }
    return {
      ...order,
      id: String(order.order_id),
      elder: order.elder_name,
      service: order.service_name,
      appointment: order.appointment_time,
      amount: Number(order.total_amount),
      status: order.order_status,
      address: order.service_address,
      caregiver: order.caregiver_name ?? '暂未提供',
      org: order.org_name ?? '暂未提供',
      work_review_status: order.work_review_status ?? null
    };
  }
  root.M2Contract = {
    base,
    listPath,
    normalizeOrder
  };
})(typeof window === 'undefined' ? globalThis : window);
