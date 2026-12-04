"""生成结构示例；全部人工合成，不连接数据库。"""
import json
from pathlib import Path
OUT=Path(__file__).resolve().parent
order={
 "order_id":1001,"elder_id":2001,"service_id":9001,
 "order_time":"2029-12-28T10:00:00","appointment_time":"2030-01-05T09:00:00",
 "order_status":"服务中","total_amount":"68.00","remark":"合成订单备注",
 "duration_minutes":60,"service_address":"阳光社区-合成住宅1号",
 "service_latitude":None,"service_longitude":None,"allowed_radius_m":None,
 "order_channel":"社区代下单","confirm_status":"未确认"}
item={"service_id":9001,"service_name":"上门做饭","service_type":"助餐","price":"68.00","duration":60,"description":None,"status":"上架","charge_unit":"次","is_subsidizable":True}
detail={key:order[key] for key in ["order_id","elder_id","service_id","order_time","appointment_time","duration_minutes","order_status","total_amount","service_address","order_channel","confirm_status","service_latitude","service_longitude","allowed_radius_m"]}
detail.update(service_name=item['service_name'],service_type=item['service_type'],service_end="2030-01-05T10:00:00",charge_unit="次",is_subsidizable=True)
def success(data,message="成功"):
 return {"code":"SUCCESS","message":message,"data":data}
def page(data):return {"items":data,"total":len(data),"page":1,"page_size":10}
examples={
 "_metadata":{"kind":"全部为合成结构示例，ID不可直接用于真实库写入","member2_review_commit":"9915660466a5bf804539c39ad1e75ed191900bbf","status":"候选规范待签认，真实HTTP尚未验收","current_ui_model_file":"current-ui-orders.mock.json"},
 "service_items":{"method":"GET","path":"/api/m2/service-items","query":{"page":1,"page_size":10,"status":"上架"},"candidate_response":success(page([item]))},
 "orders_list":{"method":"GET","path":"/api/m2/orders","query_supported_by_member2_proposal":{"page":1,"page_size":10,"order_status":"服务中"},"frontend_extensions_pending":{"keyword":"陈建国","org_id":5001},"candidate_minimum_response":success(page([order])),"requested_p0_additions":{"elder_name":"陈建国","service_name":"上门做饭"},"requested_p1_additions":{"caregiver_name":"陈敏","org_name":"阳光社区养老服务中心","work_review_status":"待审核"},"empty_response":success(page([]))},
 "order_detail":{"method":"GET","path":"/api/m2/orders/1001","candidate_19_column_response":success(detail),"requested_p0_additions":{"elder_name":"陈建国","remark":"合成订单备注"},"requested_p1_additions":{"caregiver_name":"陈敏","org_name":"阳光社区养老服务中心","work_review_status":"待审核"},"service_end_meaning":"预约预计结束，不是实际签退"},
 "create_order":{"method":"POST","path":"/api/m2/orders","current_page_body":{"elder_id":2001,"service_id":9001,"appointment_time":"2030-01-05T09:00:00","service_address":"阳光社区-合成住宅1号","order_channel":"社区代下单"},"optional_fields_not_in_current_form":{"latitude":None,"longitude":None,"radius_m":None,"remark":None},"candidate_status":201,"candidate_response":success({"order_id":1001},"订单创建成功"),"never_send":["user_id","role_code","Principal","total_amount","duration_minutes","order_status","confirm_status","schedule_id"]},
 "elder_selector":{"current_method":"GET","current_path":"/api/elders","query":{"status":"正常","page_size":200},"required_fields":{"elder_id":2001,"elder_name":"陈建国"},"useful_optional_fields":{"community_name":"阳光社区"},"final_m1_prefix":"待公共注册规范确认"},
 "candidate_errors":[{"http_status":401,"body":{"code":"AUTHENTICATION_REQUIRED","message":"需要有效登录会话","details":None}},{"http_status":403,"body":{"code":"ACCESS_DENIED","message":"记录不存在或不在当前数据范围","details":None}},{"http_status":422,"body":{"code":"VALIDATION_ERROR","message":"参数不合法","details":{"field":"appointment_time"}}},{"http_status":409,"body":{"code":"M2_SQL_51121","message":"护工或所属机构处于整改限制接单状态","details":{"sql_error_number":51121}}}],
 "client_response_adapter":{"input":"HTTP response JSON","success":"HTTP成功且code===SUCCESS，返回body.data","failure":"按HTTP和字符串code提示，不自动重放写请求，不退回Mock","status":"待公共请求封装落地后实现"}
}
(OUT/'mock-examples.json').write_text(json.dumps(examples,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert len(detail)==19 and len(order)==15 and len(item)==9
print('已生成四个端点结构示例；订单15列/详情19列/项目9列核验通过。')
