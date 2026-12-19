function initEldersPage() {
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
  const elderFilter = $('elderFilter');
  const archiveStatus = elderFilter.elements.namedItem('status');
  const archiveFilters = $('archiveStatusFilters').querySelectorAll('[data-archive-filter]');
  const detailAvatar = $('detailAvatar');
  let page = 1,
    total = 0,
    selected = null,
    editing = null,
    version = 0,
    detailVersion = 0;
  let assessmentRows = [], assessmentPage = 1, assessmentEdit = null;
  // 前端只控制按钮显示；真实授权始终由服务端 RBAC/DataScope 决定。
  const canWrite = mock || Boolean(window.Api?.can('elder_profile:write'));
  const canWriteAssessment = mock || Boolean(window.Api?.can('ability_assessment:write'));
  $('addElder').hidden = !canWrite;
  async function load() {
    const ticket = ++version;
    archiveFilters.forEach(button => {
      button.setAttribute('aria-pressed', String(button.dataset.archiveFilter === archiveStatus.value));
    });
    $('elderError').textContent = '';
    $('elderRows').innerHTML = '<tr><td colspan="6" class="table-empty">正在加载档案…</td></tr>';
    try {
      const data = await repo.list({
        ...Object.fromEntries(new FormData(elderFilter)),
        page,
        page_size: 10
      });
      if (ticket !== version) return;
      total = data.total;
      $('elderRows').innerHTML = data.items.map(e => {
        const tags = [
          [e.is_living_alone, '独居'],
          [e.is_disabled, '残疾'],
          [e.is_low_income, '低收入']
        ].filter(([value]) => value).map(([, label]) => label).join('、');
        return `<tr>
          <td><span class="cell-primary">${esc(e.elder_name)}</span></td>
          <td><span class="cell-code">${esc(e.id_card_no)}</span></td>
          <td>${esc(e.community_name)}</td>
          <td>${tags || '—'}</td>
          <td><span class="elder-status" data-status="${esc(e.archive_status)}">${esc(e.archive_status)}</span></td>
          <td class="action-cell"><button class="row-action" data-detail="${Number(e.elder_id)}">详情</button>${canWrite ? `<button class="row-action" data-edit="${Number(e.elder_id)}">编辑</button>` : ''}</td>
        </tr>`;
      }).join('') || '<tr><td colspan="6" class="table-empty">暂无符合条件的档案</td></tr>';
      $('elderCount').textContent = `共 ${total} 条 · 第 ${page} 页`;
      $('prevElder').disabled = page === 1;
      $('nextElder').disabled = page * 10 >= total;
    } catch (e) {
      if (ticket === version) {
        $('elderError').textContent = e.message;
        $('elderRows').innerHTML = '<tr><td colspan="6" class="table-empty">加载失败，请重新查询</td></tr>';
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

  function updateDetailAvatar(name, idCardNo) {
    // 居民身份证第 17 位顺序码用于选择卡通头像。
    const sequenceDigit = /^[0-9]{16}([0-9])[0-9Xx]$/.exec(idCardNo ?? '')?.[1];
    if (sequenceDigit === undefined) {
      delete detailAvatar.dataset.avatar;
      detailAvatar.textContent = Array.from(name || '档')[0];
      return;
    }
    detailAvatar.textContent = '';
    detailAvatar.dataset.avatar = Number(sequenceDigit) % 2 === 1 ? 'male' : 'female';
  }

  async function detail(id, tab = 'basic', historyPage = 1) {
    const ticket = ++detailVersion;
    if (!$('elderDetail').open || selected !== id) {
      $('detailPerson').textContent = '档案资料';
      $('detailMeta').textContent = '';
      $('detailSummary').replaceChildren();
      updateDetailAvatar();
    }
    selected = id;
    if (!$('elderDetail').open) $('elderDetail').showModal();
    document.querySelectorAll('#detailTabs button').forEach(button => {
      const active = button.dataset.tab === tab;
      button.classList.toggle('active', active);
      button.setAttribute('aria-pressed', String(active));
    });
    $('detailBody').textContent = '正在加载…';
    try {
      const data = tab === 'basic' ? await repo.detail(id) : await repo.related(id, tab, historyPage);
      if (ticket !== detailVersion) return;
      if (tab === 'basic') {
        $('detailPerson').textContent = data.elder_name;
        $('detailMeta').textContent = `档案编号 ${data.elder_id}`;
        updateDetailAvatar(data.elder_name, data.id_card_no);
        $('detailSummary').innerHTML = ['community_name', 'archive_status', 'birth_date', 'guardian_name']
          .map(key => `<dt>${labels[key]}</dt><dd>${esc(data[key])}</dd>`).join('');
        $('detailBody').innerHTML = [
          ['基本信息', ['elder_name', 'id_card_no', 'birth_date', 'archive_status']],
          ['居住与联系', ['community_name', 'address', 'guardian_name', 'guardian_phone']],
          ['照护关注', ['is_living_alone', 'is_disabled', 'is_low_income']]
        ].map(([title, keys]) => `<section class="profile-section"><h3>${title}</h3><dl class="record-description">${keys.map(k=>`<dt>${labels[k]}</dt><dd>${esc(typeof data[k]==='boolean'?(data[k]?'是':'否'):data[k])}</dd>`).join('')}</dl></section>`).join('');
        if (canWrite) $('detailBody').insertAdjacentHTML('beforeend',
          '<button class="btn btn-outline" data-delete-elder>删除档案</button>');
      } else {
        const isAssessment = tab === 'assessments';
        const editable = isAssessment && canWriteAssessment;
        if (isAssessment) {
          assessmentRows = data.items;
          assessmentPage = historyPage;
        }
        const keys = isAssessment ? ['scale_type', 'score', 'ability_level', 'assessor_name', 'assessment_date', 'valid_until'] : ['service_package_name', 'service_frequency', 'start_date', 'end_date', 'responsible_caregiver_id', 'plan_status'];
        const heads = isAssessment ? ['量表', '得分', '能力等级', '评估人', '评估日期', '有效至'] : ['方案', '频次', '开始日期', '结束日期', '责任护工ID', '状态'];
        if (editable) heads.push('操作');
        const rows = data.items.map(record => {
          const id = Number(record.assessment_id);
          const actions = editable ? `<td><button class="row-action" data-edit-assessment="${id}">编辑</button>
            <button class="row-action" data-delete-assessment="${id}">删除</button></td>` : '';
          return '<tr>' + keys.map(key => `<td>${esc(record[key])}</td>`).join('') + actions + '</tr>';
        }).join('');
        $('detailBody').innerHTML = `<p class="history-count">共 ${data.total} 条记录 · 第 ${historyPage} 页</p>
          ${editable ? '<button class="btn btn-outline" data-add-assessment>新增评估</button>' : ''}
          <div class="table-wrap"><table class="record-table"><thead><tr>${heads.map(x=>`<th>${x}</th>`).join('')}</tr></thead>
          <tbody>${rows || `<tr><td colspan="${heads.length}">暂无记录</td></tr>`}</tbody></table></div>
          <button class="btn btn-outline" data-history-page="${historyPage - 1}" ${historyPage <= 1 ? 'disabled' : ''}>上一页</button>
          <button class="btn btn-outline" data-history-page="${historyPage + 1}" ${historyPage * data.page_size >= data.total ? 'disabled' : ''}>下一页</button>`;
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
      $('editorTitle').textContent = id ? '编辑老人档案' : '新增老人档案';
      $('editorTitle').nextElementSibling.textContent = id ? '编辑基本资料，身份证号与档案状态保持不变。' : '请核对身份与联系信息，带 * 的项目为必填。';
      $('elderEditor').showModal();
    } catch (e) {
      $('elderError').textContent = e.message;
    }
  }
  archiveFilters.forEach(button => {
    button.addEventListener('click', () => {
      archiveStatus.value = button.dataset.archiveFilter;
      elderFilter.requestSubmit();
    });
  });
  elderFilter.onsubmit = e => {
    e.preventDefault();
    page = 1;
    load();
  };
  elderFilter.onreset = () => setTimeout(() => {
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
  function openAssessment(record) {
    const form = $('assessmentForm');
    form.reset();
    assessmentEdit = record?.assessment_id ?? null;
    for (const input of form.elements) {
      if (input.name && record) input.value = record[input.name] ?? '';
    }
    $('assessmentTitle').textContent = record ? '编辑能力评估' : '新增能力评估';
    $('assessmentError').textContent = '';
    $('assessmentEditor').showModal();
  }
  $('detailBody').onclick = async event => {
    const button = event.target.closest('button');
    if (!button) return;
    const flags = button.dataset;
    if (flags.historyPage) {
      const tab = document.querySelector('#detailTabs .active').dataset.tab;
      return detail(selected, tab, Number(flags.historyPage));
    }
    if ('addAssessment' in flags && canWriteAssessment) return openAssessment();
    if (flags.editAssessment && canWriteAssessment) {
      const record = assessmentRows.find(e => e.assessment_id === Number(flags.editAssessment));
      if (record) openAssessment(record);
      return;
    }
    if ('deleteElder' in flags && canWrite) {
      if (!confirm('确定删除此档案？已有订单、评估或其他关联的档案不能删除。')) return;
      button.disabled = true;
      try {
        await repo.remove(selected);
        $('elderDetail').close();
        if (page > 1 && (page - 1) * 10 >= total - 1) page--;
        await load();
        App.toast('档案已删除');
      } catch (error) {
        App.toast(error.status === 409 ? '档案已有业务关联，无法删除' : error.message);
      } finally {
        button.disabled = false;
      }
    }
    if (flags.deleteAssessment && canWriteAssessment) {
      if (!confirm('确定删除这条能力评估？')) return;
      button.disabled = true;
      try {
        await repo.removeAssessment(selected, Number(flags.deleteAssessment));
        const pageAfterDelete = assessmentRows.length === 1 ? Math.max(1, assessmentPage - 1) : assessmentPage;
        await detail(selected, 'assessments', pageAfterDelete);
        App.toast('评估已删除');
      } catch (error) {
        App.toast(error.message);
      } finally {
        button.disabled = false;
      }
    }
  };
  $('closeAssessment').onclick = () => $('assessmentEditor').close();
  $('assessmentForm').onsubmit = async event => {
    event.preventDefault();
    if (!canWriteAssessment) return;
    const values = Object.fromEntries(new FormData(event.target));
    if (values.valid_until < values.assessment_date) {
      $('assessmentError').textContent = '有效截止日不能早于评估日';
      return;
    }
    $('saveAssessment').disabled = true;
    try {
      await repo.saveAssessment(selected, assessmentEdit, values);
      $('assessmentEditor').close();
      await detail(selected, 'assessments', assessmentPage);
      App.toast('评估已保存');
    } catch (error) {
      $('assessmentError').textContent = error.message;
    } finally {
      $('saveAssessment').disabled = false;
    }
  };
  $('closeDetail').onclick = () => {
    detailVersion++;
    $('elderDetail').close();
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
      App.toast('档案已保存');
    } catch (err) {
      $('editorError').textContent = err.message;
    } finally {
      $('saveElder').disabled = false;
    }
  };
  load();
}

document.addEventListener('DOMContentLoaded', () => {
  if (!App.isRealMode?.()) {
    initEldersPage();
    return;
  }
  // 公共壳在 /me 成功后才渲染顶栏。等候该入口，避免使用缓存权限或重复请求 /me。
  const topbar = document.getElementById('topbar');
  if (topbar.childElementCount) {
    initEldersPage();
    return;
  }
  const observer = new MutationObserver(() => {
    if (!topbar.childElementCount) return;
    observer.disconnect();
    initEldersPage();
  });
  observer.observe(topbar, {childList: true});
});
