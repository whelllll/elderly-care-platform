/* M2前端由成员1接手；真实写入交由成员2接口。共享Mock对象不被修改。 */
(function() {
  const esc = v => String(v ?? '—').replace(/[&<>"']/g, c => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
  } [c]));
  const api = window.M2_MODE === 'api';
  const canCreate = () => !api || window.Api?.can('order:create') || !App.isRealMode?.();
  let page = 1,
    total = 0,
    version = 0;
  let orders = MOCK.orders.map((o, i) => ({
    ...o,
    elder: ['陈建国', '王秀兰', '李桂芳', '张德明', '刘淑珍', '赵文华', '周玉英', '吴志远', '徐惠芳', '孙国良', '朱秀英', '胡桂兰'][i] || o.elder,
    caregiver: o.status === '待派单' ? null : ['陈敏', '刘芳', '张静', '李梅'][i % 4],
    service: o.service.replace(/^M2测试-/, ''),
    order_id: 1001 + i,
    status: o.status === '待审核' ? '服务中' : o.status,
    work_review_status: o.status === '待审核' ? '待审核' : null
  }));
  const syncTabs = () => document.querySelectorAll('#orderTabs button').forEach(button => {
    const active = button.dataset.status === document.getElementById('orderFilter').elements.status.value;
    button.classList.toggle('active', active);
    button.setAttribute('aria-pressed', String(active));
  });
  const request = (path, options = {}) => {
    if (typeof window.M2_REQUEST !== 'function') throw Error('M2公共请求封装尚未接入');
    return window.M2_REQUEST(path, options);
  };
  const normalize = M2Contract.normalizeOrder;
  async function load() {
    const ticket = ++version;
    syncTabs();
    const f = Object.fromEntries(new FormData(document.getElementById('orderFilter')));
    try {
      let list;
      if (api) {
        const data = await request(M2Contract.listPath({
          page,
          page_size: 10,
          order_status: f.status
        }));
        list = data.items.map(normalize);
        total = data.total;
      } else {
        const all = orders.filter(o => (!f.keyword || (o.id + o.elder + o.caregiver).includes(f.keyword)) && (!f.status || o.status === f.status) && (!f.org || o.org === f.org));
        total = all.length;
        list = all.slice((page - 1) * 10, page * 10);
      }
      if (ticket !== version) return;
      document.getElementById('orderCount').textContent = `共 ${total} 条 · 第 ${page} 页`;
      document.getElementById('ordersBody').innerHTML = list.map(o => {
        const time = String(o.appointment || '').replace('T', ' ').split(' ');
        const stateClass = o.status === '已完成' ? '' : ['待派单', '待接单', '待服务'].includes(o.status) ? 'pending' : o.status === '服务中' ? 'ongoing' : 'inactive';
        return `<tr><td><span class="cell-primary">${esc(o.service)}</span><span class="cell-secondary cell-code">${esc(o.id)}</span></td><td><span class="cell-primary">${esc(o.elder)}</span><span class="cell-secondary">上门服务</span></td><td><span class="cell-primary">${esc(time[0])}</span><span class="cell-secondary">${esc(time[1]?.slice(0,5))}</span></td><td><span class="cell-primary">${esc(o.caregiver || (api?'暂未提供':'待分配'))}</span><span class="cell-secondary" title="${esc(o.org)}">${esc(o.org)}</span></td><td class="amount-cell"><span class="money-value">¥ ${Number(o.amount).toFixed(2)}</span></td><td><span class="record-tag ${stateClass}">${esc(o.status)}</span>${o.work_review_status?`<span class="cell-secondary">工时${esc(o.work_review_status)}</span>`:''}</td><td class="action-cell"><button class="row-action" data-order="${Number(o.order_id)}">查看</button></td></tr>`;
      }).join('') || '<tr><td colspan="7" class="table-empty">暂无符合条件的订单</td></tr>';
      document.getElementById('orderPrev').disabled = page === 1;
      document.getElementById('orderNext').disabled = page * 10 >= total;
    } catch (e) {
      if (ticket === version) {
        document.getElementById('ordersBody').innerHTML = '<tr><td colspan="7" class="table-empty">加载失败，请重试</td></tr>';
        App.toast(e.message);
      }
    }
  }
  let previousFocus = null;
  window.openModal = id => {
    previousFocus = document.activeElement;
    const element = document.getElementById(id);
    element.classList.add('open');
    element.querySelector('select, input, button')?.focus();
  };
  window.closeModal = id => {
    document.getElementById(id).classList.remove('open');
    previousFocus?.focus();
  };
  window.resetOrderFilter = () => {
    document.getElementById('orderFilter').reset();
    page = 1;
    load();
  };
  window.openCreateOrder = async () => {
    if (!canCreate()) return;
    try {
      const elders = api ? (await request('/api/m1/elders?status=正常&page_size=200')).items : orders.map((o, i) => ({
        elder_id: 2001 + i,
        elder_name: o.elder
      }));
      const services = api ? (await request(M2Contract.base + '/service-items?status=上架&page_size=200')).items : [{
        service_id: 9001,
        service_name: '上门做饭'
      }];
      document.getElementById('newOrderElder').innerHTML = elders.map(e => `<option value="${Number(e.elder_id)}">${esc(e.elder_name)}</option>`).join('');
      document.getElementById('newOrderService').innerHTML = services.map(s => `<option value="${Number(s.service_id)}">${esc(s.service_name)}</option>`).join('');
      if (!elders.length || !services.length) {
        App.toast('当前没有可下单的老人或上架项目');
        return;
      }
      if (api && App.isRealMode?.()) {
        document.getElementById('newOrderDate').value = '';
        document.getElementById('newOrderAddress').value = '';
      }
      openModal('createModal');
    } catch (e) {
      App.toast(e.message);
    }
  };
  window.confirmCreateOrder = async () => {
    if (!canCreate()) return;
    const elder = document.getElementById('newOrderElder'),
      service = document.getElementById('newOrderService'),
      when = document.getElementById('newOrderDate').value + 'T' + document.getElementById('newOrderTime').value + ':00',
      address = document.getElementById('newOrderAddress').value.trim();
    if (!elder.value || !service.value || !address.includes('-') || !address.split('-').slice(1).join('-').trim() || !Number.isFinite(Date.parse(when)) || new Date(when) <= new Date()) {
      App.toast('请选择老人、项目、未来预约时间及“社区-详细地址”');
      return;
    }
    const button = document.getElementById('saveOrder');
    button.disabled = true;
    try {
      const payload = {
        elder_id: Number(elder.value),
        service_id: Number(service.value),
        appointment_time: when,
        service_address: address,
        order_channel: ({ELDER:'电话', FAMILY:'家属端'})[App.getUser()?.role_code] || '社区代下单'
      };
      if (api) await request(M2Contract.base + '/orders', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: payload
      });
      else orders.unshift({
        order_id: Math.max(...orders.map(o => o.order_id)) + 1,
        id: 'MOCK-' + Date.now(),
        elder: elder.selectedOptions[0].textContent,
        service: service.selectedOptions[0].textContent,
        appointment: when,
        address,
        status: '待派单',
        amount: 60,
        caregiver: '未派单',
        org: '阳光社区养老服务中心'
      });
      closeModal('createModal');
      page = 1;
      await load();
      App.toast(api ? '订单已创建' : 'Mock订单已创建，未写数据库');
    } catch (e) {
      App.toast(e.message);
    } finally {
      button.disabled = false;
    }
  };
  window.initOrdersPage = () => {
    document.getElementById('addOrder').hidden = !canCreate();
    if (api) {
      for (const field of ['keyword', 'org']) {
        const element = document.getElementById('orderFilter').elements[field];
        element.disabled = true;
        element.title = '第一阶段真实接口暂不支持此筛选';
        if (field === 'keyword') element.placeholder = '关键词筛选暂不支持';
        else element.options[0].textContent = '机构筛选暂不支持';
      }
    }
    document.getElementById('createModal').addEventListener('keydown', event => {
      if (event.key === 'Escape') {
        closeModal('createModal');
        return;
      }
      if (event.key !== 'Tab') return;
      const elements = [...event.currentTarget.querySelectorAll('button, input, select')].filter(e => !e.disabled);
      const first = elements[0],
        last = elements.at(-1);
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    });
    document.getElementById('orderMode').textContent = api ? '业务数据' : '演示数据';
    document.getElementById('orderMode').title = api ? '当前数据来自业务接口' : '合成订单，仅当前页面内存生效；未连接数据库';
    document.getElementById('orderTabs').onclick = e => {
      const button = e.target.closest('[data-status]');
      if (!button) return;
      document.getElementById('orderFilter').elements.status.value = button.dataset.status;
      page = 1;
      load();
    };
    document.getElementById('orderFilter').onsubmit = e => {
      e.preventDefault();
      page = 1;
      load();
    };
    document.getElementById('orderPrev').onclick = () => {
      page--;
      load();
    };
    document.getElementById('orderNext').onclick = () => {
      page++;
      load();
    };
    document.getElementById('ordersBody').onclick = async e => {
      const id = Number(e.target.dataset.order);
      if (!id) return;
      try {
        const data = api ? await request(M2Contract.base + '/orders/' + id) : orders.find(o => o.order_id === id);
        const item = api ? normalize(data) : data;
        document.getElementById('orderDetailBody').innerHTML = Object.entries({
          id: '订单编号',
          elder: '老人',
          service: '服务项目',
          appointment: '预约时间',
          org: '机构',
          caregiver: '护工',
          address: '服务地址',
          status: '订单状态',
          amount: '金额',
          remark: '备注',
          work_review_status: '工时审核状态'
        }).map(([key, label]) => '<dt>' + label + '</dt><dd>' + esc(key === 'work_review_status' && api ? item[key] ?? '暂未提供' : item[key]) + '</dd>').join('');
        document.getElementById('orderDetail').showModal();
      } catch (err) {
        App.toast(err.message);
      }
    };
    load();
  };
})();
