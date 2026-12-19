/* 仅用于前端壳/Mock 演示；接入真实测试库后需替换为接口数据。 */
window.MOCK = {
  elders: [
    { elder_id: 16, elder_name: "M3T2030阳光老人01", community_name: "阳光社区", archive_status: "正常" },
    { elder_id: 17, elder_name: "M3T2030阳光老人02", community_name: "阳光社区", archive_status: "正常" },
    { elder_id: 18, elder_name: "M3T2030阳光老人03", community_name: "阳光社区", archive_status: "正常" },
    { elder_id: 19, elder_name: "M3T2030阳光老人04", community_name: "阳光社区", archive_status: "正常" }
  ],
  user: {
    name: "演示用户",
    role: "COMMUNITY_ADMIN",
    roleName: "社区管理员",
    org: "阳光社区养老服务中心"
  },
  stats: {
    elders: 36,
    normalElders: 34,
    activeCaregivers: 20,
    openOrders: 12,
    openEvents: 3,
    pendingSubsidy: 6
  },
  orders: [
    { id: "ORD-20300105-001", elder: "M3T2030阳光老人01", service: "M2测试-上门做饭", appointment: "2030-01-05 09:00", caregiver: "M3T2030护工01", org: "阳光社区养老服务中心", status: "服务中", amount: 68.00, address: "阳光社区1号楼2单元", remark: "M3T2030联调专用" },
    { id: "ORD-20300105-002", elder: "M3T2030阳光老人02", service: "M2测试-上门做饭", appointment: "2030-01-05 09:00", caregiver: "M3T2030护工02", org: "阳光社区养老服务中心", status: "待服务", amount: 68.00, address: "阳光社区2号楼1单元", remark: "M3T2030联调专用" },
    { id: "ORD-20300105-003", elder: "M3T2030阳光老人03", service: "M2测试-上门做饭", appointment: "2030-01-05 09:00", caregiver: "M3T2030护工03", org: "阳光社区养老服务中心", status: "已完成", amount: 68.00, address: "阳光社区3号楼3单元", remark: "M3T2030联调专用" },
    { id: "ORD-20300105-004", elder: "M3T2030阳光老人04", service: "M2测试-上门做饭", appointment: "2030-01-05 09:00", caregiver: "M3T2030护工04", org: "阳光社区养老服务中心", status: "待接单", amount: 68.00, address: "阳光社区4号楼2单元", remark: "M3T2030联调专用" },
    { id: "ORD-20300105-005", elder: "M3T2030阳光老人05", service: "M2测试-上门做饭", appointment: "2030-01-05 09:00", caregiver: "M3T2030护工05", org: "阳光社区养老服务中心", status: "待派单", amount: 68.00, address: "阳光社区5号楼1单元", remark: "M3T2030联调专用" },
    { id: "ORD-20300105-006", elder: "M3T2030阳光老人06", service: "M2测试-上门做饭", appointment: "2030-01-05 09:00", caregiver: "M3T2030护工06", org: "阳光社区养老服务中心", status: "服务中", amount: 68.00, address: "阳光社区6号楼2单元", remark: "M3T2030联调专用" },
    { id: "ORD-20300105-007", elder: "M3T2030阳光老人07", service: "M2测试-上门做饭", appointment: "2030-01-05 09:00", caregiver: "M3T2030护工07", org: "阳光社区养老服务中心", status: "待服务", amount: 68.00, address: "阳光社区7号楼1单元", remark: "M3T2030联调专用" },
    { id: "ORD-20300105-008", elder: "M3T2030阳光老人08", service: "M2测试-上门做饭", appointment: "2030-01-05 09:00", caregiver: "M3T2030护工08", org: "阳光社区养老服务中心", status: "已完成", amount: 68.00, address: "阳光社区8号楼3单元", remark: "M3T2030联调专用" },
    { id: "ORD-20300105-009", elder: "M3T2030阳光老人09", service: "M2测试-上门做饭", appointment: "2030-01-05 09:00", caregiver: "M3T2030护工09", org: "阳光社区养老服务中心", status: "已取消", amount: 68.00, address: "阳光社区9号楼2单元", remark: "M3T2030联调专用" },
    { id: "ORD-20300105-010", elder: "M3T2030阳光老人10", service: "M2测试-上门做饭", appointment: "2030-01-05 09:00", caregiver: "M3T2030护工10", org: "阳光社区养老服务中心", status: "待接单", amount: 68.00, address: "阳光社区10号楼1单元", remark: "M3T2030联调专用" },
    { id: "ORD-20300105-011", elder: "M3T2030阳光老人11", service: "M2测试-上门做饭", appointment: "2030-01-05 09:00", caregiver: "M3T2030护工11", org: "阳光社区养老服务中心", status: "待派单", amount: 68.00, address: "阳光社区11号楼2单元", remark: "M3T2030联调专用" },
    { id: "ORD-20300105-012", elder: "M3T2030阳光老人12", service: "M2测试-上门做饭", appointment: "2030-01-05 09:00", caregiver: "M3T2030护工12", org: "阳光社区养老服务中心", status: "待服务", amount: 68.00, address: "阳光社区12号楼3单元", remark: "M3T2030联调专用" }
  ],
  devices: [
    { id: "DEV-001", sn: "M4TEST-DEV-001", elder: "M3T2030阳光老人01", type: "血压计", position: "卧室床头", status: "正常", bind: "2030-01-01" },
    { id: "DEV-002", sn: "M4TEST-DEV-002", elder: "M3T2030阳光老人02", type: "跌倒雷达", position: "卫生间门口", status: "正常", bind: "2030-01-02" },
    { id: "DEV-003", sn: "M4TEST-DEV-003", elder: "M3T2030阳光老人03", type: "一键呼叫", position: "客厅", status: "故障", bind: "2030-01-03" },
    { id: "DEV-004", sn: "M4TEST-DEV-004", elder: "M3T2030阳光老人04", type: "心电贴", position: "卧室", status: "正常", bind: "2030-01-04" }
  ],
  vitals: [
    { time: "2030-01-05 09:12", elder: "M3T2030阳光老人01", type: "收缩压", value: "148 mmHg", abnormal: true, device: "M4TEST-DEV-001" },
    { time: "2030-01-05 09:12", elder: "M3T2030阳光老人01", type: "心率", value: "76 次/分", abnormal: false, device: "M4TEST-DEV-001" },
    { time: "2030-01-05 09:20", elder: "M3T2030阳光老人02", type: "跌倒告警", value: "1", abnormal: true, device: "M4TEST-DEV-002" },
    { time: "2030-01-05 09:28", elder: "M3T2030阳光老人03", type: "血氧", value: "91 %", abnormal: true, device: "M4TEST-DEV-003" },
    { time: "2030-01-05 09:35", elder: "M3T2030阳光老人04", type: "舒张压", value: "82 mmHg", abnormal: false, device: "M4TEST-DEV-004" }
  ],
  events: [
    { id: "EVT-20300105-001", elder: "M3T2030阳光老人02", level: "紧急", source: "设备告警", status: "待响应", happen_time: "2030-01-05 09:20", deadline: "2030-01-05 09:35", responder: "—" },
    { id: "EVT-20300105-002", elder: "M3T2030阳光老人03", level: "重要", source: "设备告警", status: "处置中", happen_time: "2030-01-05 09:28", deadline: "2030-01-05 10:28", responder: "社区值班员01" },
    { id: "EVT-20300105-003", elder: "M3T2030阳光老人01", level: "一般", source: "家属呼叫", status: "已闭环", happen_time: "2030-01-05 09:12", deadline: "2030-01-05 11:12", responder: "护理员03", arrive_time: "2030-01-05 09:26", dispose_result: "已到场查看，老人状态稳定。", close_time: "2030-01-05 09:40" }
  ],
  caregivers: [
    "M3T2030护工01", "M3T2030护工02", "M3T2030护工03", "M3T2030护工04",
    "M3T2030护工05", "M3T2030护工06", "M3T2030护工07", "M3T2030护工08",
    "M3T2030护工09", "M3T2030护工10", "M3T2030护工11", "M3T2030护工12"
  ]
};
