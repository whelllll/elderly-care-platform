/* 将统一库快照映射为前端原型使用的 MOCK 形状；仅在快照文件存在时生效。 */
(function () {
  const snap = window.YANGLAO_SNAPSHOT;
  if (!snap || !window.MOCK || !snap.tables) return;
  const rows = name => (snap.tables[name] && snap.tables[name].rows) || [];
  const elders = rows("elder_profile");
  const users = rows("sys_user");
  const devices = rows("monitor_device");
  const vitals = rows("vital_sign");
  const events = rows("emergency_event");
  const orders = rows("service_order");
  const caregivers = rows("caregiver");
  const services = rows("service_item");
  const dispatches = rows("dispatch_record");
  const subs = rows("subsidy_application");
  const byElder = new Map(elders.map(x => [Number(x.elder_id), x]));
  const byUser = new Map(users.map(x => [Number(x.user_id), x]));
  const byCaregiver = new Map(caregivers.map(x => [Number(x.caregiver_id), x]));
  const byService = new Map(services.map(x => [Number(x.service_id), x]));
  const byDispatch = new Map(dispatches.map(x => [Number(x.order_id), x]));
  const elderName = id => (byElder.get(Number(id)) || {}).elder_name || ("老人" + id);

  MOCK.elders = elders.map(e => ({
    elder_id: e.elder_id, elder_name: e.elder_name,
    community_name: e.community_name, archive_status: e.archive_status
  }));

  MOCK.devices = devices.map(d => ({
    id: "DEV-" + String(d.device_id).padStart(3, "0"),
    device_id: d.device_id, elder_id: d.elder_id, elder: elderName(d.elder_id),
    sn: d.device_sn, device_sn: d.device_sn,
    type: d.device_type, device_type: d.device_type,
    position: d.install_position, install_position: d.install_position,
    status: d.device_status, device_status: d.device_status,
    bind: (d.bind_time || "").slice(0, 10), bind_time: d.bind_time,
    unbind_time: d.unbind_time
  }));

  MOCK.vitals = vitals.map(v => ({
    vital_id: v.vital_id, elder_id: v.elder_id,
    elder: elderName(v.elder_id), device_id: v.device_id,
    time: v.collect_time, collect_time: v.collect_time,
    type: v.indicator_type, indicator_type: v.indicator_type,
    value: v.indicator_value, indicator_value: v.indicator_value,
    abnormal: !!v.is_abnormal, is_abnormal: !!v.is_abnormal,
    source: v.data_source, data_source: v.data_source,
    device: (devices.find(d => Number(d.device_id) === Number(v.device_id)) || {}).device_sn || ""
  }));

  MOCK.events = events.map(e => {
    const user = byUser.get(Number(e.responder_id));
    return {
      id: "EVT-" + String(e.event_id).padStart(3, "0"), event_id: e.event_id,
      elder_id: e.elder_id, elder: elderName(e.elder_id),
      level: e.event_level, event_level: e.event_level,
      source: e.trigger_source, trigger_source: e.trigger_source,
      status: e.event_status, event_status: e.event_status,
      happen_time: e.happen_time, deadline: e.response_deadline,
      response_deadline: e.response_deadline, responder_id: e.responder_id,
      responder: user ? user.real_name : "—", responder_name: user ? user.real_name : "—",
      arrive_time: e.arrive_time, dispose_result: e.dispose_result,
      close_time: e.close_time
    };
  });

  MOCK.orders = orders.map(o => {
    const dispatch = byDispatch.get(Number(o.order_id));
    const caregiver = dispatch ? byCaregiver.get(Number(dispatch.caregiver_id)) : null;
    const service = byService.get(Number(o.service_id));
    return {
      id: "ORD-" + String(o.order_id).padStart(3, "0"), order_id: o.order_id,
      elder: elderName(o.elder_id), elder_id: o.elder_id,
      community: (byElder.get(Number(o.elder_id)) || {}).community_name || "—",
      service: service ? service.service_name : "—", service_id: o.service_id,
      appointment: o.appointment_time, caregiver: caregiver ? caregiver.caregiver_name : "—",
      status: o.order_status, amount: o.total_amount, address: o.service_address,
      remark: o.remark
    };
  });

  const activeCaregivers = caregivers.length;
  const pendingSubsidy = subs.filter(s => ["待社区初审", "街道复审中"].includes(s.audit_status)).length;
  const openEvents = events.filter(e => ["待响应", "处置中"].includes(e.event_status)).length;
  MOCK.stats = Object.assign({}, MOCK.stats, {
    elders: elders.length,
    activeCaregivers: activeCaregivers,
    openOrders: orders.length,
    pendingSubsidy: pendingSubsidy,
    openEvents: openEvents
  });
  MOCK.subsidyApplications = subs;
  MOCK.workRecords = rows("work_record");
  MOCK.rectifications = rows("rectification");

  // 首页待处理事项使用快照事件与补贴申报，替换演示假名字。
  const pendingEvents = events
    .filter(e => ["待响应", "处置中"].includes(e.event_status))
    .slice()
    .sort((a, b) => String(a.response_deadline || "").localeCompare(String(b.response_deadline || "")));
  MOCK.pending = pendingEvents.slice(0, 3).map(e => [
    `${elderName(e.elder_id)} · ${e.event_level}事件`,
    String(e.response_deadline || "").slice(11, 16),
    e.event_status === "待响应" ? "red" : "gray"
  ]).concat(subs.filter(x => ["待社区初审", "街道复审中"].includes(x.audit_status)).slice(0, 3).map(x => [
    `补贴申报待审核（${elderName(x.elder_id)}）`, "", "red"
  ]));

  // 首页健康预警使用快照中的异常体征，避免继续显示演示假名字。
  const abnormal = vitals
    .filter(v => v.is_abnormal)
    .slice()
    .sort((a, b) => String(b.collect_time || "").localeCompare(String(a.collect_time || "")));
  MOCK.alerts = abnormal.slice(0, 2).map(v => [
    elderName(v.elder_id),
    `${v.indicator_type || ""} ${v.indicator_value || ""}`.trim(),
    String(v.collect_time || "").slice(11, 16)
  ]);
})();
