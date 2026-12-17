/* Beijing wall-clock formatting and a dependency-free calendar. No API paths or fixtures. */
(function () {
  'use strict';
  const formatter = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' });
  function inputTime(value) {
    if (typeof value !== 'string' || !/(Z|[+-]\d{2}:\d{2})$/i.test(value) || !Number.isFinite(Date.parse(value))) return '';
    const parts = formatter.formatToParts(new Date(value));
    const get = k => parts.find(p => p.type === k).value.padStart(k === 'year' ? 4 : 2, '0');
    return `${get('year')}-${get('month')}-${get('day')}T${get('hour')}:${get('minute')}:${get('second')}`;
  }
  const displayTime = value => inputTime(value).replace('T', ' ') || '未提供';
  const date = value => inputTime(value).slice(0, 10);
  function iso(value) { return value ? value + (value.length === 16 ? ':00' : '') + '+08:00' : ''; }
  function addDay(value, count = 1) { const stamp = new Date(value + 'T00:00:00+08:00'); stamp.setUTCDate(stamp.getUTCDate() + count); return date(stamp.toISOString()); }
  function windowFor(month) {
    const first = month + '-01';
    const actual = (new Date(first + 'T12:00:00+08:00').getUTCDay() + 6) % 7;
    const start = addDay(first, -actual);
    const next = new Date(first + 'T12:00:00+08:00'); next.setUTCMonth(next.getUTCMonth() + 1);
    const nextMonth = date(next.toISOString()).slice(0, 7) + '-01';
    const days = Math.ceil((Date.parse(nextMonth + 'T00:00:00+08:00') - Date.parse(start + 'T00:00:00+08:00')) / 86400000 / 7) * 7;
    return { start, end: addDay(start, days), days };
  }
  function capacity(item) {
    return Number.isInteger(item.assigned_order_count) && Number.isInteger(item.remaining_capacity) && item.assigned_order_count >= 0 && item.remaining_capacity === item.max_orders - item.assigned_order_count
      ? `${item.assigned_order_count} / ${item.max_orders} · 剩余 ${item.remaining_capacity}` : '容量信息待后端提供';
  }
  async function allPages(api, params, isCurrent) {
    const items = [], ids = new Set(); let expected;
    for (let page = 1; ; page++) {
      const data = await api.list('schedules', { ...params, page, page_size: 200 });
      if (!isCurrent()) return null;
      if (!Array.isArray(data.items) || !Number.isInteger(data.total) || data.total < 0 || data.total > 5000) throw new Error('日历响应无效或超出5000条，请缩小筛选范围；未展示不完整日历。');
      if (expected != null && expected !== data.total) throw new Error('排班在加载期间发生变化，请重试。');
      expected = data.total;
      for (const item of data.items) {
        if (!Number.isInteger(item.schedule_id) || ids.has(item.schedule_id) || !inputTime(item.start_time) || !inputTime(item.end_time) || !(Date.parse(item.end_time) > Date.parse(item.start_time))) throw new Error('日历分页出现重复或无效班次，请重试。');
        ids.add(item.schedule_id); items.push(item);
      }
      if (items.length === expected) return items;
      if (items.length > expected || !data.items.length) throw new Error('日历分页不完整，请重试。');
    }
  }
  function render(container, month, items, openDetail) {
    const grid = document.createElement('div'); grid.className = 'm3-calendar-grid'; const range = windowFor(month);
    for (const label of ['周一', '周二', '周三', '周四', '周五', '周六', '周日']) { const head = document.createElement('div'); head.className = 'm3-calendar-weekday'; head.textContent = label; grid.append(head); }
    const sorted = [...items].sort((a, b) => Date.parse(a.start_time) - Date.parse(b.start_time) || a.schedule_id - b.schedule_id);
    for (let i = 0; i < range.days; i++) {
      const day = addDay(range.start, i), next = addDay(day), cell = document.createElement('section');
      cell.className = 'm3-calendar-day' + (day.startsWith(month) ? '' : ' m3-calendar-outside'); cell.dataset.date = day; cell.setAttribute('aria-label', day);
      const title = document.createElement('h3'); title.textContent = day.slice(5); cell.append(title);
      for (const item of sorted.filter(s => Date.parse(s.start_time) < Date.parse(next + 'T00:00:00+08:00') && Date.parse(s.end_time) > Date.parse(day + 'T00:00:00+08:00'))) {
        const event = document.createElement('button'); event.type = 'button'; event.className = 'm3-calendar-event'; event.dataset.scheduleId = item.schedule_id;
        const continued = date(item.start_time) < day;
        const crosses = date(item.start_time) !== date(item.end_time);
        const segmentStart = continued ? '00:00' : inputTime(item.start_time).slice(11, 16);
        const segmentEnd = date(item.end_time) > day ? '24:00' : inputTime(item.end_time).slice(11, 16);
        const text = `${item.caregiver_name ?? '护工' + item.caregiver_id} · #${item.schedule_id}\n${continued ? '续班 · ' : ''}${segmentStart}–${segmentEnd}${crosses ? '（跨日）' : ''}\n${item.schedule_status} · ${capacity(item)}`;
        event.textContent = text; event.title = displayTime(item.start_time) + ' → ' + displayTime(item.end_time) + '\n' + text;
        event.addEventListener('click', () => openDetail(item.schedule_id)); cell.append(event);
      }
      grid.append(cell);
    }
    container.replaceChildren(grid);
  }
  window.M3Schedules = { inputTime, displayTime, iso, date, addDay, windowFor, capacity, allPages, render };
})();
