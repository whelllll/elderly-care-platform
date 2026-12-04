document.addEventListener('DOMContentLoaded', () => {
  if (!App.getUser()) return;
  const $ = id => document.getElementById(id),
    esc = v => String(v ?? '—').replace(/[&<>"']/g, c => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;'
    } [c]));
  const mock = window.M1_MODE !== 'api',
    repo = mock ? M1Data.memory() : M1Data.remote(window.M1_REQUEST);
  let page = 1,
    total = 0,
    selected = null,
    editing = null,
    version = 0,
    detailVersion = 0;
  const canWrite = mock || App.getUser()?.role === 'COMMUNITY_ADMIN';
  $('addElder').hidden = !canWrite;
  $('dataMode').textContent = mock ? 'Mock 演示 · 当前页面内存数据，刷新后恢复；未连接数据库' : '接口模式 · 公共请求封装接入，失败不会回退Mock';
  async function load() {
    const ticket = ++version;
    $('elderError').textContent = '';
    $('elderRows').innerHTML = '<tr><td colspan="5">正在加载…</td></tr>';
    try {
      const data = await repo.list({
        ...Object.fromEntries(new FormData($('elderFilter'))),
        page,
        page_size: 10
      });
      if (ticket !== version) return;
      total = data.total;
      $('elderRows').innerHTML = data.items.map(e => `<tr><td>${esc(e.elder_name)}</td><td>${esc(e.id_card_no)}</td><td>${esc(e.community_name)}</td><td>${esc(e.archive_status)}</td><td><button class="btn btn-sm" data-detail="${Number(e.elder_id)}">详情</button> ${canWrite?`<button class="btn btn-sm" data-edit="${Number(e.elder_id)}">编辑</button>`:''}</td></tr>`).join('') || '<tr><td colspan="5">暂无符合条件的档案</td></tr>';
      $('elderCount').textContent = `共 ${total} 条 · 第 ${page} 页`;
      $('prevElder').disabled = page === 1;
      $('nextElder').disabled = page * 10 >= total;
    } catch (e) {
      if (ticket === version) {
        $('elderError').textContent = e.message;
        $('elderRows').innerHTML = '<tr><td colspan="5">加载失败，请重新查询</td></tr>';
      }
    }
  }
  const labels = {
    elder_name: '姓名',
    id_card_no: '身份证',
    birth_date: '出生日期',
    community_name: '社区',
    address: '地址',
    guardian_name: '监护人',
    guardian_phone: '监护人电话',
    archive_status: '档案状态',
    is_living_alone: '独居',
    is_disabled: '残疾',
    is_low_income: '低收入'
  };
  async function detail(id, tab = 'basic') {
    const ticket = ++detailVersion;
    selected = id;
    $('elderDetail').hidden = false;
    $('detailBody').textContent = '正在加载…';
    try {
      const data = tab === 'basic' ? await repo.detail(id) : await repo.related(id, tab);
      if (ticket !== detailVersion) return;
      if (tab === 'basic') $('detailBody').innerHTML = '<dl>' + Object.entries(labels).map(([k, v]) => `<dt>${v}</dt><dd>${esc(typeof data[k]==='boolean'?(data[k]?'是':'否'):data[k])}</dd>`).join('') + '</dl>';
      else {
        const keys = tab === 'assessments' ? ['scale_type', 'score', 'ability_level', 'assessment_date', 'valid_until'] : ['service_package_name', 'service_frequency', 'start_date', 'end_date', 'responsible_caregiver_id', 'plan_status'];
        const heads = tab === 'assessments' ? ['量表', '得分', '能力等级', '评估日期', '有效至'] : ['方案', '频次', '开始日期', '结束日期', '责任护工ID', '状态'];
        $('detailBody').innerHTML = `<p>共 ${data.total} 条，展示前 ${data.items.length} 条</p><div class="table-wrap"><table><thead><tr>${heads.map(x=>`<th>${x}</th>`).join('')}</tr></thead><tbody>${data.items.map(e=>'<tr>'+keys.map(k=>`<td>${esc(e[k])}</td>`).join('')+'</tr>').join('')||`<tr><td colspan="${keys.length}">暂无记录</td></tr>`}</tbody></table></div>`;
      }
    } catch (e) {
      if (ticket === detailVersion) $('detailBody').textContent = e.message;
    }
  }
  async function edit(id) {
    editing = id || null;
    $('elderForm').reset();
    $('editorError').textContent = '';
    try {
      const data = id ? await repo.detail(id) : {};
      for (const [k, v] of Object.entries(data)) {
        const input = $('elderForm').elements.namedItem(k);
        if (input) {
          if (input.type === 'checkbox') input.checked = Boolean(v);
          else input.value = v ?? '';
        }
      }
      $('elderForm').elements.id_card_no.disabled = Boolean(id);
      const now = new Date();
      $('elderForm').elements.birth_date.max = `${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,'0')}-${String(now.getDate()).padStart(2,'0')}`;
      $('editorTitle').textContent = id ? '编辑基本资料（身份证与状态保持不变）' : '新增档案';
      $('elderEditor').showModal();
    } catch (e) {
      $('elderError').textContent = e.message;
    }
  }
  $('elderFilter').onsubmit = e => {
    e.preventDefault();
    page = 1;
    load();
  };
  $('elderFilter').onreset = () => setTimeout(() => {
    page = 1;
    load();
  });
  $('prevElder').onclick = () => {
    page--;
    load();
  };
  $('nextElder').onclick = () => {
    page++;
    load();
  };
  $('elderRows').onclick = e => {
    if (e.target.dataset.detail) detail(Number(e.target.dataset.detail));
    if (e.target.dataset.edit) edit(Number(e.target.dataset.edit));
  };
  $('detailTabs').onclick = e => {
    if (e.target.dataset.tab) detail(selected, e.target.dataset.tab);
  };
  $('closeDetail').onclick = () => {
    detailVersion++;
    $('elderDetail').hidden = true;
  };
  $('addElder').onclick = () => edit();
  $('cancelEdit').onclick = () => $('elderEditor').close();
  $('elderForm').onsubmit = async e => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.target));
    for (const k of ['is_living_alone', 'is_disabled', 'is_low_income']) data[k] = e.target.elements[k].checked;
    for (const k of ['guardian_name', 'guardian_phone']) data[k] = data[k] || null;
    $('saveElder').disabled = true;
    try {
      const saved = await repo.save(editing, data);
      $('elderEditor').close();
      await load();
      await detail(saved.elder_id);
      App.toast(mock ? '演示档案已保存，未写数据库' : '档案已保存');
    } catch (err) {
      $('editorError').textContent = err.message;
    } finally {
      $('saveElder').disabled = false;
    }
  };
  load();
});
