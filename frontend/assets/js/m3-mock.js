/* Synthetic in-memory fixtures ONLY. Reload resets edits. No database connection. */
(function () {
  'use strict';
  window.M3Mock = { create() {
    const organizations = [{ org_id: 9101, org_name: '演示机构甲（虚构）' }];
    const communities = ['演示东社区', '演示西社区'];
    const services = [{ service_id: 9201, service_name: '演示助餐项目（虚构）' }, { service_id: 9202, service_name: '演示清洁项目（虚构）' }];
    const caregivers = Array.from({ length: 23 }, (_, i) => ({ caregiver_id: 9301 + i, caregiver_name: '演示护工' + String(i + 1).padStart(2, '0'), org_id: 9101, phone: '0000000' + String(i + 1).padStart(4, '0'), service_area: communities[i % 2], employment_status: ['在岗', '停用', '离职'][i % 3] }));
    const certificates = caregivers.slice(0, 13).map((c, i) => ({ certificate_id: 9401 + i, caregiver_id: c.caregiver_id, certificate_no: 'DEMO-CERT-' + (i + 1), certificate_type: '演示证书', service_id: services[i % 2].service_id, qualification_level: '演示等级', valid_from: '2020-01-01', valid_to: i % 3 === 0 ? '2021-12-31' : '2099-12-31', certificate_status: ['有效', '暂停', '吊销'][i % 3] }));
    const month = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit' }).formatToParts(new Date());
    const prefix = month.find(p => p.type === 'year').value + '-' + month.find(p => p.type === 'month').value;
    const stamp = (day, time) => prefix + '-' + String(day).padStart(2, '0') + 'T' + time + ':00+08:00';
    const schedules = Array.from({ length: 15 }, (_, i) => ({ schedule_id: 9701 + i, caregiver_id: 9301 + i, start_time: stamp(i + 1, '08:00'), end_time: stamp(i + 1, '16:00'), max_orders: 3, schedule_status: ['开放', '关闭', '取消'][i % 3] }));
    Object.assign(schedules[0], { start_time: stamp(1, '22:00'), end_time: stamp(2, '06:00') });
    Object.assign(schedules[1], { caregiver_id: 9301, start_time: stamp(2, '06:00'), end_time: stamp(2, '14:00'), max_orders: 2 });
    Object.assign(schedules[13], { start_time: stamp(4, '22:00'), end_time: stamp(5, '00:00') });
    const prior = new Date(prefix + '-01T00:00:00+08:00'); prior.setUTCDate(prior.getUTCDate() - 1);
    const priorDay = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(prior);
    const priorDate = ['year', 'month', 'day'].map(k => priorDay.find(p => p.type === k).value).join('-');
    Object.assign(schedules[14], { start_time: priorDate + 'T22:00:00+08:00', end_time: stamp(1, '02:00') });
    // Dispatch fixtures are query sources, never editable schedule columns.
    const dispatches = [{ dispatch_id: 9801, schedule_id: 9701, dispatch_status: '待接单' }, { dispatch_id: 9802, schedule_id: 9701, dispatch_status: '已接单', order_completed: true }, { dispatch_id: 9803, schedule_id: 9701, dispatch_status: '已拒绝' }, { dispatch_id: 9804, schedule_id: 9702, dispatch_status: '已撤回' }];
    let nextCaregiver = 9501, nextCertificate = 9601, nextSchedule = 9901, failNext = false;
    const clone = value => JSON.parse(JSON.stringify(value));
    async function run(fn) { await new Promise(resolve => setTimeout(resolve, 180)); if (failNext) { failNext = false; throw { code: 503, message: '演示请求失败，请重试（未连接后端）' }; } return clone(fn()); }
    const table = r => ({ caregivers, certificates, schedules })[r];
    const key = r => ({ caregivers: 'caregiver_id', certificates: 'certificate_id', schedules: 'schedule_id' })[r];
    function decorate(r, item) {
      if (r === 'schedules') {
        const caregiver = caregivers.find(c => c.caregiver_id === item.caregiver_id);
        const linked = dispatches.filter(d => d.schedule_id === item.schedule_id);
        const count = new Set(linked.filter(d => ['待接单', '已接单'].includes(d.dispatch_status)).map(d => d.dispatch_id)).size;
        return { ...item, caregiver_name: caregiver?.caregiver_name, org_id: caregiver?.org_id, org_name: organizations.find(o => o.org_id === caregiver?.org_id)?.org_name, assigned_order_count: count, remaining_capacity: item.max_orders - count, has_dispatches: linked.length > 0 };
      }
      return { ...item, ...(r === 'caregivers' ? { org_name: organizations.find(o => o.org_id === item.org_id)?.org_name } : { caregiver_name: caregivers.find(c => c.caregiver_id === item.caregiver_id)?.caregiver_name, service_name: services.find(s => s.service_id === item.service_id)?.service_name }) };
    }
    return {
      mode: 'mock', failOnce() { failNext = true; },
      identity: () => run(() => ({ role_code: 'ORG_MANAGER', org_id: 9101 })),
      options: () => run(() => ({ organizations, communities, services, caregivers: caregivers.map(c => ({ caregiver_id: c.caregiver_id, caregiver_name: c.caregiver_name })) })),
      list: (r, p) => run(() => {
        const result = table(r).filter(item => Object.entries(p).every(([name, value]) => {
          if (!value || ['page', 'page_size'].includes(name)) return true;
          if (r === 'schedules' && name === 'date_from') return Date.parse(item.end_time) > Date.parse(value);
          if (r === 'schedules' && name === 'date_to') return Date.parse(item.start_time) < Date.parse(value);
          if (r === 'schedules' && name === 'org_id') return String(caregivers.find(c => c.caregiver_id === item.caregiver_id)?.org_id) === String(value);
          if (name === 'keyword') return (item.caregiver_name + ' ' + item.phone).toLowerCase().includes(String(value).toLowerCase());
          if (name === 'certificate_no') return item.certificate_no.toLowerCase().includes(String(value).toLowerCase());
          return String(item[name]) === String(value);
        }));
        return { items: result.slice((p.page - 1) * p.page_size, p.page * p.page_size).map(x => decorate(r, x)), total: result.length, page: Number(p.page), page_size: Number(p.page_size) };
      }),
      detail: (r, id) => run(() => { const item = table(r).find(x => x[key(r)] === id); if (!item) throw { code: 404, message: '记录不存在' }; return decorate(r, item); }),
      save: (r, id, body) => run(() => {
        if (r === 'schedules') {
          const allowed = ['caregiver_id', 'start_time', 'end_time', 'max_orders', 'schedule_status'];
          if (Object.keys(body).some(k => !allowed.includes(k))) throw { code: 422, message: '排班写入只能包含五个可编辑字段' };
          if (id != null && dispatches.some(d => d.schedule_id === id)) throw { code: 409, message: '已有派单的班次修改规则待确认，演示暂不开放修改。' };
          if (!caregivers.some(c => c.caregiver_id === body.caregiver_id) || !Number.isInteger(body.max_orders) || body.max_orders < 1 || body.max_orders > 2147483647 || !['开放', '关闭', '取消'].includes(body.schedule_status) || !Number.isFinite(Date.parse(body.start_time)) || !(Date.parse(body.end_time) > Date.parse(body.start_time))) throw { code: 422, message: '排班参数不合法，请检查时间、容量和状态' };
          const conflict = schedules.find(s => s.schedule_id !== id && s.caregiver_id === body.caregiver_id && s.schedule_status !== '取消' && body.schedule_status !== '取消' && Date.parse(s.start_time) < Date.parse(body.end_time) && Date.parse(body.start_time) < Date.parse(s.end_time));
          if (conflict) throw { code: 409, message: `排班冲突：与班次 ${conflict.schedule_id} 重叠；关闭班次也参与校验，允许首尾相接。`, details: { schedule_id: conflict.schedule_id } };
        }
        if (r === 'certificates' && certificates.some(x => x.certificate_id !== id && x.caregiver_id === body.caregiver_id && x.certificate_no === body.certificate_no)) throw { code: 409, message: '同一护工的证书号码不可重复，一张证书仅关联一个项目。' };
        if (id == null) { const item = { ...body, [key(r)]: r === 'caregivers' ? nextCaregiver++ : r === 'certificates' ? nextCertificate++ : nextSchedule++ }; table(r).push(item); return decorate(r, item); }
        const item = table(r).find(x => x[key(r)] === id); if (!item) throw { code: 404, message: '记录不存在' }; Object.assign(item, body); return decorate(r, item);
      })
    };
  } };
})();
