# 全局 ER 图

结构来源为整合基准 `b759385` 的正式 DDL，共 23 张表、254 个字段、42 条去重后的逻辑外键。
图中仅展开主键和外键。复合唯一键与字段定义见《全组数据字典》。

```mermaid
erDiagram
    service_org {
        INT org_id PK
    }
    elder_profile {
        INT elder_id PK
    }
    ability_assessment {
        INT assessment_id PK
        INT elder_id FK
    }
    care_plan {
        INT plan_id PK
        INT elder_id FK
        INT responsible_caregiver_id FK
    }
    care_plan_item {
        INT plan_item_id PK
        INT plan_id FK
        INT service_id FK
    }
    service_item {
        INT service_id PK
    }
    service_order {
        INT order_id PK
        INT elder_id FK
        INT service_id FK
    }
    dispatch_record {
        INT dispatch_id PK
        INT order_id FK
        INT caregiver_id FK
        INT schedule_id FK
    }
    caregiver {
        INT caregiver_id PK
        INT org_id FK
    }
    caregiver_certificate {
        INT certificate_id PK
        INT caregiver_id FK
        INT service_id FK
    }
    caregiver_schedule {
        INT schedule_id PK
        INT caregiver_id FK
    }
    work_record {
        INT work_id PK
        INT schedule_id FK
        INT dispatch_id FK
    }
    monitor_device {
        INT device_id PK
        INT elder_id FK
    }
    vital_sign {
        INT vital_id PK
        INT device_id FK
        INT elder_id FK
    }
    emergency_event {
        INT event_id PK
        INT elder_id FK
        INT responder_id FK
    }
    sys_user {
        INT user_id PK
        INT org_id FK
        INT elder_id FK
        INT caregiver_id FK
    }
    subsidy_policy {
        INT policy_id PK
        INT service_item_id FK
    }
    subsidy_application {
        INT application_id PK
        INT elder_id FK
        INT policy_id FK
        INT current_auditor_id FK
    }
    subsidy_application_item {
        INT item_id PK
        INT application_id FK
        INT order_id FK
        INT work_id FK
    }
    subsidy_audit_log {
        INT audit_id PK
        INT application_id FK
        INT auditor_id FK
    }
    quality_inspection {
        INT inspection_id PK
        INT order_id FK
        INT caregiver_id FK
        INT inspector_id FK
    }
    rectification {
        INT rectify_id PK
        INT inspection_id FK
        INT caregiver_id FK
        INT org_id FK
        INT reviewer_id FK
    }
    rectification_review_log {
        INT review_log_id PK
        INT rectify_id FK
        INT reviewer_id FK
    }
    elder_profile ||..o{ ability_assessment : "elder_id"
    elder_profile ||..o{ care_plan : "elder_id"
    caregiver |o..o{ care_plan : "responsible_caregiver_id"
    care_plan ||..o{ care_plan_item : "plan_id"
    service_item ||..o{ care_plan_item : "service_id"
    service_org ||..o{ caregiver : "org_id"
    caregiver ||..o{ caregiver_certificate : "caregiver_id"
    service_item ||..o{ caregiver_certificate : "service_id"
    caregiver ||..o{ caregiver_schedule : "caregiver_id"
    caregiver ||..o{ dispatch_record : "caregiver_id"
    service_order ||..o{ dispatch_record : "order_id"
    caregiver_schedule ||..o{ dispatch_record : "schedule_id"
    elder_profile ||..o{ emergency_event : "elder_id"
    sys_user |o..o{ emergency_event : "responder_id"
    elder_profile ||..o{ monitor_device : "elder_id"
    caregiver |o..o{ quality_inspection : "caregiver_id"
    sys_user ||..o{ quality_inspection : "inspector_id"
    service_order |o..o{ quality_inspection : "order_id"
    caregiver |o..o{ rectification : "caregiver_id"
    quality_inspection ||..o{ rectification : "inspection_id"
    service_org ||..o{ rectification : "org_id"
    sys_user |o..o{ rectification : "reviewer_id"
    rectification ||..o{ rectification_review_log : "rectify_id"
    sys_user |o..o{ rectification_review_log : "reviewer_id"
    elder_profile ||..o{ service_order : "elder_id"
    service_item ||..o{ service_order : "service_id"
    sys_user |o..o{ subsidy_application : "current_auditor_id"
    elder_profile ||..o{ subsidy_application : "elder_id"
    subsidy_policy ||..o{ subsidy_application : "policy_id"
    subsidy_application ||..o{ subsidy_application_item : "application_id"
    service_order ||..o| subsidy_application_item : "order_id"
    work_record |o..o{ subsidy_application_item : "work_id"
    subsidy_application ||..o{ subsidy_audit_log : "application_id"
    sys_user ||..o{ subsidy_audit_log : "auditor_id"
    service_item ||..o{ subsidy_policy : "service_item_id"
    caregiver |o..o{ sys_user : "caregiver_id"
    elder_profile |o..o{ sys_user : "elder_id"
    service_org |o..o{ sys_user : "org_id"
    monitor_device ||..o{ vital_sign : "device_id"
    elder_profile ||..o{ vital_sign : "elder_id"
    dispatch_record ||..o| work_record : "dispatch_id"
    caregiver_schedule ||..o{ work_record : "schedule_id"
```
