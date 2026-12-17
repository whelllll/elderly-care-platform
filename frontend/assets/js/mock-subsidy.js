/* M5 补贴与质量 · Mock 数据（成员5维护，独立于公共 mock.js）
 * 字段口径 = member5 视图/表真实列名（vw_M5_ApplicationProgress / vw_M5_SubsidyTrace /
 * dbo.rectification / dbo.rectification_review_log），接入真实接口后整文件替换为 API 调用。
 * 演示数据仅供前端壳联调，不写入任何数据库；正式验收必须用独立测试库真实链路数据。 */
window.MOCK_M5 = {
  /* ---- 申报列表（vw_M5_ApplicationProgress 口径） ---- */
  applications: [
    { application_id: 1, settle_cycle: "2026-11", elder_id: 101, elder_name: "王秀兰", community_name: "阳光社区", policy_id: 1, policy_name: "高龄津贴（80岁以上）", target_category: "高龄老人", subsidy_mode: "按比例", subsidy_ratio: 0.70, order_count: 3, item_count: 3, abnormal_count: 1, total_hours: 3.50, application_amount: 183.60, self_pay_amount: 78.40, audit_status: "待社区初审", current_auditor_id: null, audit_finish_time: null, pay_status: "未拨付", pay_time: null, pay_voucher_no: null, create_by: "系统汇总", create_time: "2026-12-01 09:30:00", audit_days: 3, progress_stage: "审核中" },
    { application_id: 2, settle_cycle: "2026-11", elder_id: 102, elder_name: "李国栋", community_name: "阳光社区", policy_id: 2, policy_name: "失能照护补贴（中度）", target_category: "失能老人", subsidy_mode: "按比例", subsidy_ratio: 0.60, order_count: 2, item_count: 2, abnormal_count: 0, total_hours: 2.00, application_amount: 136.00, self_pay_amount: 90.67, audit_status: "社区初审中", current_auditor_id: 7, audit_finish_time: null, pay_status: "未拨付", pay_time: null, pay_voucher_no: null, create_by: "系统汇总", create_time: "2026-11-30 14:00:00", audit_days: 4, progress_stage: "审核中" },
    { application_id: 3, settle_cycle: "2026-10", elder_id: 103, elder_name: "张桂芳", community_name: "和平里社区", policy_id: 1, policy_name: "高龄津贴（80岁以上）", target_category: "高龄老人", subsidy_mode: "定额", subsidy_ratio: null, order_count: 4, item_count: 4, abnormal_count: 1, total_hours: 4.50, application_amount: 262.00, self_pay_amount: 118.00, audit_status: "审核通过", current_auditor_id: null, audit_finish_time: "2026-11-08 16:20:00", pay_status: "已拨付", pay_time: "2026-11-10 10:00:00", pay_voucher_no: "PAY-20261110-003", create_by: "系统汇总", create_time: "2026-11-05 09:00:00", audit_days: 3, progress_stage: "已办结" },
    { application_id: 4, settle_cycle: "2026-10", elder_id: 104, elder_name: "陈守业", community_name: "阳光社区", policy_id: 2, policy_name: "失能照护补贴（中度）", target_category: "失能老人", subsidy_mode: "按比例", subsidy_ratio: 0.60, order_count: 2, item_count: 2, abnormal_count: 2, total_hours: 1.50, application_amount: 102.00, self_pay_amount: 0.00, audit_status: "审核驳回", current_auditor_id: null, audit_finish_time: "2026-11-09 11:00:00", pay_status: "未拨付", pay_time: null, pay_voucher_no: null, create_by: "系统汇总", create_time: "2026-11-06 10:30:00", audit_days: 3, progress_stage: "需补正" },
    { application_id: 5, settle_cycle: "2026-10", elder_id: 105, elder_name: "赵德海", community_name: "和平里社区", policy_id: 3, policy_name: "经济困难老人服务补贴", target_category: "低收入老人", subsidy_mode: "定额", subsidy_ratio: null, order_count: 1, item_count: 1, abnormal_count: 0, total_hours: 1.00, application_amount: 68.00, self_pay_amount: 0.00, audit_status: "审核通过", current_auditor_id: null, audit_finish_time: "2026-11-07 15:00:00", pay_status: "未拨付", pay_time: null, pay_voucher_no: null, create_by: "系统汇总", create_time: "2026-11-04 08:50:00", audit_days: 3, progress_stage: "待拨付" }
  ],

  /* ---- 申报明细（vw_M5_SubsidyTrace 口径，按 application_id 索引） ---- */
  items: {
    1: [
      { item_id: 11, application_id: 1, order_id: 9001, service_name: "上门做饭（助餐）", charge_unit: "次", is_subsidizable: 1, order_status: "已完成", order_amount: 68.00, service_amount: 68.00, subsidy_amount: 47.60, self_pay_amount: 20.40, work_id: 5011, valid_hours: 1.00, verify_result: "通过", trace_result: "可追溯", reconcile_gap: 0.00, actual_ratio: 0.70 },
      { item_id: 12, application_id: 1, order_id: 9002, service_name: "助洁服务", charge_unit: "次", is_subsidizable: 1, order_status: "已完成", order_amount: 68.00, service_amount: 68.00, subsidy_amount: 47.60, self_pay_amount: 20.40, work_id: 5012, valid_hours: 1.50, verify_result: "通过", trace_result: "可追溯", reconcile_gap: 0.00, actual_ratio: 0.70 },
      { item_id: 13, application_id: 1, order_id: 9003, service_name: "陪诊服务", charge_unit: "次", is_subsidizable: 1, order_status: "已完成", order_amount: 68.00, service_amount: 68.00, subsidy_amount: 88.40, self_pay_amount: 37.60, work_id: null, valid_hours: null, verify_result: "工时缺失", trace_result: "缺工时记录", reconcile_gap: -58.00, actual_ratio: null }
    ],
    2: [
      { item_id: 21, application_id: 2, order_id: 9011, service_name: "上门做饭（助餐）", charge_unit: "次", is_subsidizable: 1, order_status: "已完成", order_amount: 68.00, service_amount: 68.00, subsidy_amount: 40.80, self_pay_amount: 27.20, work_id: 5021, valid_hours: 1.00, verify_result: "通过", trace_result: "可追溯", reconcile_gap: 0.00, actual_ratio: 0.60 },
      { item_id: 22, application_id: 2, order_id: 9012, service_name: "助浴服务", charge_unit: "次", is_subsidizable: 1, order_status: "已完成", order_amount: 68.00, service_amount: 68.00, subsidy_amount: 40.80, self_pay_amount: 27.20, work_id: 5022, valid_hours: 1.00, verify_result: "通过", trace_result: "可追溯", reconcile_gap: 0.00, actual_ratio: 0.60 }
    ],
    3: [
      { item_id: 31, application_id: 3, order_id: 9021, service_name: "上门做饭（助餐）", charge_unit: "次", is_subsidizable: 1, order_status: "已完成", order_amount: 68.00, service_amount: 68.00, subsidy_amount: 68.00, self_pay_amount: 0.00, work_id: 5031, valid_hours: 1.00, verify_result: "通过", trace_result: "可追溯", reconcile_gap: 0.00, actual_ratio: 1.00 },
      { item_id: 32, application_id: 3, order_id: 9022, service_name: "康复理疗", charge_unit: "次", is_subsidizable: 0, order_status: "已完成", order_amount: 128.00, service_amount: 128.00, subsidy_amount: 26.00, self_pay_amount: 118.00, work_id: 5032, valid_hours: 1.50, verify_result: "金额超限", trace_result: "项目不可补贴", reconcile_gap: -16.00, actual_ratio: 0.20 },
      { item_id: 33, application_id: 3, order_id: 9023, service_name: "助洁服务", charge_unit: "次", is_subsidizable: 1, order_status: "已完成", order_amount: 68.00, service_amount: 68.00, subsidy_amount: 68.00, self_pay_amount: 0.00, work_id: 5033, valid_hours: 1.00, verify_result: "通过", trace_result: "可追溯", reconcile_gap: 0.00, actual_ratio: 1.00 },
      { item_id: 34, application_id: 3, order_id: 9024, service_name: "日间照料", charge_unit: "次", is_subsidizable: 1, order_status: "已完成", order_amount: 66.00, service_amount: 66.00, subsidy_amount: 66.00, self_pay_amount: 0.00, work_id: null, valid_hours: null, verify_result: "工时缺失", trace_result: "缺工时记录", reconcile_gap: 0.00, actual_ratio: 1.00 }
    ],
    4: [
      { item_id: 41, application_id: 4, order_id: 9031, service_name: "助洁服务", charge_unit: "次", is_subsidizable: 1, order_status: "已完成", order_amount: 68.00, service_amount: 68.00, subsidy_amount: 40.80, self_pay_amount: 27.20, work_id: null, valid_hours: null, verify_result: "工时缺失", trace_result: "缺工时记录", reconcile_gap: 0.00, actual_ratio: 0.60 },
      { item_id: 42, application_id: 4, order_id: 9032, service_name: "上门做饭（助餐）", charge_unit: "次", is_subsidizable: 1, order_status: "已完成", order_amount: 34.00, service_amount: 34.00, subsidy_amount: 20.40, self_pay_amount: 13.60, work_id: 5041, valid_hours: 0.50, verify_result: "通过", trace_result: "可追溯", reconcile_gap: 0.00, actual_ratio: 0.60 }
    ],
    5: [
      { item_id: 51, application_id: 5, order_id: 9041, service_name: "日间照料", charge_unit: "次", is_subsidizable: 1, order_status: "已完成", order_amount: 68.00, service_amount: 68.00, subsidy_amount: 68.00, self_pay_amount: 0.00, work_id: 5051, valid_hours: 1.00, verify_result: "通过", trace_result: "可追溯", reconcile_gap: 0.00, actual_ratio: 1.00 }
    ]
  },

  /* ---- 审核员（演示指派） ---- */
  auditors: [
    { auditor_id: 7, name: "社区初审员·周敏", role: "社区初审" },
    { auditor_id: 8, name: "街道复审员·吴刚", role: "街道复审" }
  ],

  /* ---- 整改列表（dbo.rectification 口径） ---- */
  rectifications: [
    { rectify_id: 1, inspection_id: 3, caregiver_id: 5, caregiver_name: "刘芳", org_id: 1, org_name: "阳光社区养老服务中心", rectify_scope: "护工", problem_desc: "签到定位缺失，无法核实上门真实性", rectify_requirement: "3日内补传定位凭证并说明原因", rectify_deadline: "2026-12-06", rectify_status: "待复查", submit_time: "2026-12-02 15:00:00", review_time: null, reviewer_id: null, reviewer_name: null, review_result: null, restrict_flag: "Y", release_time: null, review_count: 1 },
    { rectify_id: 2, inspection_id: 4, caregiver_id: 6, caregiver_name: "孙强", org_id: 1, org_name: "阳光社区养老服务中心", rectify_scope: "护工", problem_desc: "服务质量抽查不达标（拒绝对话）", rectify_requirement: "重新参加服务规范培训并通过考核", rectify_deadline: "2026-12-08", rectify_status: "复查不通过", submit_time: "2026-12-01 10:00:00", review_time: "2026-12-03 09:30:00", reviewer_id: 7, reviewer_name: "周敏", review_result: "不通过", restrict_flag: "Y", release_time: null, review_count: 2 },
    { rectify_id: 3, inspection_id: 5, caregiver_id: null, org_id: 2, org_name: "和平里日间照料中心", rectify_scope: "机构", problem_desc: "机构工时记录缺失率超 20%", rectify_requirement: "完成全部缺漏工时补录并提交说明", rectify_deadline: "2026-12-10", rectify_status: "整改中", submit_time: null, review_time: null, reviewer_id: null, reviewer_name: null, review_result: null, restrict_flag: "Y", release_time: null, review_count: 0 },
    { rectify_id: 4, inspection_id: 6, caregiver_id: 9, caregiver_name: "王丽", org_id: 2, org_name: "和平里日间照料中心", rectify_scope: "护工", problem_desc: "越界签到（服务地址与围栏不符）", rectify_requirement: "说明越界原因并补交现场照片", rectify_deadline: "2026-11-30", rectify_status: "复查通过", submit_time: "2026-11-28 09:00:00", review_time: "2026-11-29 14:00:00", reviewer_id: 8, reviewer_name: "吴刚", review_result: "通过", restrict_flag: "N", release_time: "2026-11-29 14:00:05", review_count: 1 },
    { rectify_id: 5, inspection_id: 7, caregiver_id: 10, caregiver_name: "赵磊", org_id: 1, org_name: "阳光社区养老服务中心", rectify_scope: "护工", problem_desc: "工时填报与订单时长不符", rectify_requirement: "修正工时记录并提交核对说明", rectify_deadline: "2026-11-25", rectify_status: "逾期未改", submit_time: null, review_time: null, reviewer_id: null, reviewer_name: null, review_result: null, restrict_flag: "Y", release_time: null, review_count: 0 }
  ],

  /* ---- 整改复查留痕（rectification_review_log 口径，按 rectify_id 索引） ---- */
  rect_logs: {
    1: [ { log_id: 1, rectify_id: 1, review_seq: 1, review_result: "不通过", review_time: "2026-12-02 16:00:00", reviewer_id: 7, reviewer_name: "周敏", review_remark: "定位凭证只补传一半，要求重新提交" } ],
    2: [ { log_id: 2, rectify_id: 2, review_seq: 1, review_result: "部分通过", review_time: "2026-12-02 10:00:00", reviewer_id: 7, reviewer_name: "周敏", review_remark: "培训记录已交，考核未通过" },
         { log_id: 3, rectify_id: 2, review_seq: 2, review_result: "不通过", review_time: "2026-12-03 09:30:00", reviewer_id: 7, reviewer_name: "周敏", review_remark: "第二次考核仍未达标" } ],
    3: [],
    4: [ { log_id: 4, rectify_id: 4, review_seq: 1, review_result: "通过", review_time: "2026-11-29 14:00:00", reviewer_id: 8, reviewer_name: "吴刚", review_remark: "情况属实（家属陪同外出），予以解除限制" } ],
    5: []
  },

  /* ---- 质量抽查（quality_inspection 口径） ---- */
  inspections: [
    { inspection_id: 1, object_type: "订单", order_id: 9001, caregiver_id: null, inspect_method: "电话回访", inspect_source: "系统随机", inspect_time: "2026-12-01 10:00:00", inspector_id: 4, inspector_name: "民政监管员", inspector_org: "海淀区民政局监管科", score: 92.0, score_level: "优秀", authenticity: "真实", problem_tags: null, inspect_result: "合格", rectify_flag: "N", rectify_deadline: null, inspect_status: "已完成", remark: "服务记录完整" },
    { inspection_id: 2, object_type: "护工", order_id: null, caregiver_id: 5, inspect_method: "上门核查", inspect_source: "投诉转办", inspect_time: "2026-11-28 09:30:00", inspector_id: 4, inspector_name: "民政监管员", inspector_org: "海淀区民政局监管科", score: 58.0, score_level: "不合格", authenticity: "部分真实", problem_tags: "签到定位缺失", inspect_result: "不合格", rectify_flag: "Y", rectify_deadline: "2026-12-05", inspect_status: "已完成", remark: "已生成整改单" },
    { inspection_id: 3, object_type: "订单", order_id: 9003, caregiver_id: null, inspect_method: "系统稽核", inspect_source: "专项整治", inspect_time: "2026-11-26 15:00:00", inspector_id: 4, inspector_name: "民政监管员", inspector_org: "海淀区民政局监管科", score: 78.0, score_level: "良好", authenticity: "部分真实", problem_tags: "服务记录不完整", inspect_result: "基本合格", rectify_flag: "N", rectify_deadline: null, inspect_status: "已完成", remark: null }
  ],

  /* ---- 限制看板（vw_M5_OrgBlocked / vw_M5_CaregiverBlocked 口径） ---- */
  org_blocked: [
    { org_id: 1, org_name: "阳光社区养老服务中心", blocked_count: 2, earliest_deadline: "2026-12-06", latest_deadline: "2026-12-08", latest_problem: "服务质量抽查不达标（拒绝对话）" },
    { org_id: 2, org_name: "和平里日间照料中心", blocked_count: 1, earliest_deadline: "2026-12-10", latest_deadline: "2026-12-10", latest_problem: "机构工时记录缺失率超 20%" }
  ],
  caregiver_blocked: [
    { caregiver_id: 5, caregiver_name: "刘芳", org_id: 1, org_name: "阳光社区养老服务中心", block_level: "护工级", blocked_count: 1, earliest_deadline: "2026-12-06", latest_deadline: "2026-12-06", latest_problem: "签到定位缺失，无法核实上门真实性" },
    { caregiver_id: 6, caregiver_name: "孙强", org_id: 1, org_name: "阳光社区养老服务中心", block_level: "护工级", blocked_count: 1, earliest_deadline: "2026-12-08", latest_deadline: "2026-12-08", latest_problem: "服务质量抽查不达标（拒绝对话）" },
    { caregiver_id: 9, caregiver_name: "王丽", org_id: 2, org_name: "和平里日间照料中心", block_level: "护工级", blocked_count: 1, earliest_deadline: "2026-11-30", latest_deadline: "2026-11-30", latest_problem: "越界签到（服务地址与围栏不符）" },
    { caregiver_id: 10, caregiver_name: "赵磊", org_id: 1, org_name: "阳光社区养老服务中心", block_level: "护工级", blocked_count: 1, earliest_deadline: "2026-11-25", latest_deadline: "2026-11-25", latest_problem: "工时填报与订单时长不符" }
  ]
};
