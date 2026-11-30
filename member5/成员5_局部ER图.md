# 成员5 局部 E-R 图（补贴核算 + 质量监管模块）

> commit `44a2d78` 口径：成员5 自有 7 张业务表；跨模块父表（成员1 老人档案、成员2 服务订单、成员3 机构/护工/服务项目、成员4 账号）以引用实体画出，不展开其属性。

```mermaid
erDiagram
    %% ---- 跨模块父表（引用，不展开） ----
    SERVICE_ITEM["service_item 服务项目(成员3)"]
    ELDER_PROFILE["elder_profile 老人档案(成员1)"]
    SERVICE_ORDER["service_order 服务订单(成员2)"]
    CAREGIVER["caregiver 护工(成员3)"]
    SERVICE_ORG["service_org 服务机构(成员3)"]
    SYS_USER["sys_user 系统账号(成员4)"]

    %% ---- 补贴核算 ----
    SUBSIDY_POLICY ||--o{ SUBSIDY_APPLICATION : "policy_id 政策依据"
    SERVICE_ITEM ||--o{ SUBSIDY_POLICY : "service_item_id 项目定价"
    ELDER_PROFILE ||--o{ SUBSIDY_APPLICATION : "elder_id 老人申报"
    SYS_USER |o--o{ SUBSIDY_APPLICATION : "current_auditor_id 预分配(可空)"
    SUBSIDY_APPLICATION ||--|{ SUBSIDY_APPLICATION_ITEM : "application_id 申报明细(1..N)"
    SERVICE_ORDER ||--o{ SUBSIDY_APPLICATION_ITEM : "order_id 订单计入"
    SUBSIDY_APPLICATION ||--o{ SUBSIDY_AUDIT_LOG : "application_id 审核留痕"
    SYS_USER ||--o{ SUBSIDY_AUDIT_LOG : "auditor_id 经办人"

    %% ---- 质量监管 ----
    SERVICE_ORDER ||--o{ QUALITY_INSPECTION : "order_id 订单抽查"
    CAREGIVER ||--o{ QUALITY_INSPECTION : "caregiver_id 护工抽查"
    SYS_USER ||--o{ QUALITY_INSPECTION : "inspector_id 抽查执行"
    QUALITY_INSPECTION ||--o| RECTIFICATION : "inspection_id 不合格转整改"
    SERVICE_ORG ||--o{ RECTIFICATION : "org_id 机构级整改"
    CAREGIVER ||--o{ RECTIFICATION : "caregiver_id 护工级整改"
    SYS_USER ||--o{ RECTIFICATION : "reviewer_id 复查人"
    RECTIFICATION ||--o{ RECTIFICATION_REVIEW_LOG : "rectify_id 多轮复查留痕(0..N)"
    SYS_USER ||--o{ RECTIFICATION_REVIEW_LOG : "reviewer_id 复查经办"

    SUBSIDY_POLICY {
        int policy_id PK
        int service_item_id FK
        nvarchar policy_status
    }
    SUBSIDY_APPLICATION {
        int application_id PK
        int policy_id FK
        int elder_id FK
        int current_auditor_id FK "NULL=可认领,非空=仅指定人"
        nvarchar audit_status "待社区初审/街道复审中/..."
    }
    SUBSIDY_APPLICATION_ITEM {
        int item_id PK
        int application_id FK
        int order_id FK
        decimal subsidy_amount
        decimal self_paid
    }
    SUBSIDY_AUDIT_LOG {
        int log_id PK
        int application_id FK
        int auditor_id FK
        nvarchar action
    }
    QUALITY_INSPECTION {
        int inspection_id PK
        int order_id FK "与caregiver_id互斥"
        int caregiver_id FK
        int inspector_id FK
        nvarchar inspect_result
        nvarchar inspect_status
    }
    RECTIFICATION {
        int rectify_id PK
        int inspection_id FK
        int org_id FK "机构级时非空"
        int caregiver_id FK "护工级时非空"
        int reviewer_id FK
        nvarchar rectify_status "含复查不通过可重提(方案A)"
        char restrict_flag "Y=限制接单"
    }
    RECTIFICATION_REVIEW_LOG {
        int review_log_id PK
        int rectify_id FK
        int review_seq "同单内轮次序号"
        nvarchar review_result
        int reviewer_id FK
        datetime2 review_time
    }
```

## 关系与基数说明

| 关系 | 基数 | 业务规则 |
|---|---|---|
| 服务项目 → 补贴政策 | 1 : 0..N | 政策按项目定价 |
| 补贴政策 → 申报单 | 1 : 0..N | 一张申报单只挂一个政策 |
| 老人档案 → 申报单 | 1 : 0..N | 重复申报由 `usp_M5_CreateApplication` 拦截 |
| 申报单 → 申报明细 | 1 : 1..N | 金额勾稽 `CK_M5_item_reconcile`（补贴+自付 ≤ 服务金额） |
| 服务订单 → 申报明细 | 1 : 0..N | 明细必须引用真实订单 |
| 账号 → 申报单（预分配） | 1 : 0..N | `current_auditor_id` NULL 可认领 / 非空仅指定人；流转即清空（`usp_M5_AuditAdvance`） |
| 申报单 → 审核日志 | 1 : 0..N | 全程留痕，经办人记实际操作人 |
| 订单/护工 → 质量抽查 | 1 : 0..N | 对象互斥 `CK_M5_insp_object_exclusive`（订单 XOR 护工） |
| 抽查 → 整改单 | 1 : 0..1 | 仅"不合格/基本合格"且 `rectify_flag='Y'` 转整改 |
| 机构/护工 → 整改单 | 1 : 0..N | 二选一：机构级（org_id 非空）或护工级（caregiver_id 非空），决定限制扩散范围 |
| 整改单 → 复查留痕 | 1 : 0..N | **方案甲**：每轮复查（通过/部分通过/不通过）由 `TR_M5_Rect_ReviewLog` 自动写入，seq 递增、原结论永不覆盖；**未复查的单为 0 条**（实测整合库 20 张整改单、0 条留痕），复查动作才从 1 开始逐轮累积 |

## 状态机要点（跨实体）

- **申报单**：待社区初审 → 街道复审中 → 已通过/已驳回；节点流转 = 状态变更 + 清空 current_auditor_id + 写日志（原子，`usp_M5_AuditAdvance`）
- **整改单**：待整改 → 待复查 → 复查通过（解除限制）/ 待整改（部分通过）/ 复查不通过 →（方案A）可重新提交回到待复查；`restrict_flag` 由 `TR_M5_Rect_SyncFlag` 同步，限制范围（护工级/机构级）决定 `vw_M5_CaregiverBlocked` / `vw_M5_OrgBlocked` 的输出
- **复查历史**：主表保留最新结论供限制逻辑与视图使用；完整历史查 `rectification_review_log`（Python/联调按 rectify_id + review_seq 排序）
