"""Remaining M3 reads/writes. No database creation or transaction ownership."""
from datetime import datetime
from sqlalchemy import select, func
from persistence_python.base_dao import BaseDAO
from persistence_python.member3_dao import Member3DAO
from persistence_python.models import DispatchRecord, ServiceOrder, SubsidyApplicationItem, WorkRecord
from persistence_python.procedures import lock_order_actions
from persistence_python.permissions import require
from .repository import Repository
from .service import BusinessError, request_model, integrity_error
from . import schemas as s
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from pydantic import ValidationError, TypeAdapter

class OperationsRepository(Repository):
    def dao(self, kind):
        if kind in {'schedule','work'}:
            return BaseDAO('caregiver_schedule' if kind=='schedule' else 'work_record')
        return super().dao(kind)

    def statement(self, kind, actor, query):
        dao=self.dao(kind); c=dao.model.__table__.c
        stmt=dao._query(actor)
        from persistence_python.models import Caregiver, CaregiverSchedule
        for key,value in query.model_dump(exclude={'page','page_size'},exclude_none=True).items():
            if key=='org_id':
                ids=select(Caregiver.caregiver_id).where(Caregiver.org_id==value)
                stmt=stmt.where(c.caregiver_id.in_(ids)) if kind=='schedule' else stmt.where(c.schedule_id.in_(select(CaregiverSchedule.schedule_id).where(CaregiverSchedule.caregiver_id.in_(ids))))
            elif key=='caregiver_id' and kind=='work': stmt=stmt.where(c.schedule_id.in_(select(CaregiverSchedule.schedule_id).where(CaregiverSchedule.caregiver_id==value)))
            elif key=='start_time': stmt=stmt.where(c.end_time > value) if kind=='schedule' else stmt.where(c.check_in_time >= value)
            elif key=='end_time': stmt=stmt.where(c.start_time < value) if kind=='schedule' else stmt.where(c.check_in_time < value)
            else: stmt=stmt.where(c[key]==value)
        return stmt

    def page(self, session, actor, kind, query):
        stmt=self.statement(kind,actor,query)
        total=session.scalar(select(func.count()).select_from(stmt.subquery()))
        key=self.dao(kind).model.__table__.c['schedule_id' if kind=='schedule' else 'work_id']
        rows=session.scalars(stmt.order_by(key).offset((query.page-1)*query.page_size).limit(query.page_size))
        return [self.present(session,kind,row) for row in rows],total

    def present(self, session, kind, row):
        data={c.name:getattr(row,c.name) for c in row.__table__.c}
        if kind=='schedule':
            data['accepted_orders']=session.scalar(select(func.count()).select_from(DispatchRecord).where(DispatchRecord.schedule_id==row.schedule_id,DispatchRecord.dispatch_status=='已接单'))
            data['assigned_order_count']=session.scalar(select(func.count()).select_from(DispatchRecord).where(DispatchRecord.schedule_id==row.schedule_id,DispatchRecord.dispatch_status.in_(('待接单','已接单'))))
            data['remaining_capacity']=max(0,row.max_orders-data['assigned_order_count'])
            data['has_dispatches']=session.scalar(select(DispatchRecord.dispatch_id).where(DispatchRecord.schedule_id==row.schedule_id).limit(1)) is not None
        else:
            data['order_id']=session.scalar(select(DispatchRecord.order_id).where(DispatchRecord.dispatch_id==row.dispatch_id))
        return data

    def lock(self,session): lock_order_actions(session)

    def overlap(self,session,actor,values,pk):
        if values.get('schedule_status') == '取消':
            return False
        dao=self.dao('schedule'); c=dao.model.__table__.c
        stmt=dao._query(actor).where(c.schedule_status!='取消',c.caregiver_id==values['caregiver_id'],c.start_time<values['end_time'],c.end_time>values['start_time'])
        if pk: stmt=stmt.where(c.schedule_id!=pk)
        return session.scalar(stmt.limit(1)) is not None

    def protected(self,session,current):
        # Global reference existence is used only after scoped work visibility check.
        order=session.scalar(select(ServiceOrder.order_status).join(DispatchRecord,DispatchRecord.order_id==ServiceOrder.order_id).where(DispatchRecord.dispatch_id==current['dispatch_id']))
        ref=session.scalar(select(SubsidyApplicationItem.work_id).where(SubsidyApplicationItem.work_id==current['work_id']).limit(1))
        return order in {'已完成','已取消'} or ref is not None

    def action(self,session,actor,operation,request,pk=None):
        dao=Member3DAO()
        if operation=='review': row=dao.review(session,actor,pk,**request.model_dump())
        else: row=getattr(dao,operation)(session,actor,request.dispatch_id,request.location)
        return self.present(session,'work',row)

    def summary(self,session,actor,query):
        from sqlalchemy import table, column
        from persistence_python.permissions.data_scope import caregiver_ids
        v=table('v_M3_MonthlyEffectiveWork', *(column(k) for k in ('caregiver_id','caregiver_name','org_id','service_area','work_month','approved_record_count','effective_minutes_total','effective_hours_total')), schema='dbo')
        stmt=select(v).where(v.c.caregiver_id.in_(caregiver_ids(actor)),v.c.work_month==datetime(query.year,query.month,1).date()).order_by(v.c.caregiver_id)
        if query.caregiver_id is not None: stmt=stmt.where(v.c.caregiver_id==query.caregiver_id)
        rows=session.execute(stmt).mappings()
        return dict(year=query.year,month=query.month,items=[{k:(str(value) if k=='effective_hours_total' else value.isoformat() if hasattr(value,'isoformat') else value) for k,value in row.items()} for row in rows])

class OperationsService:
    def __init__(self,repository=None): self.repo=repository or OperationsRepository()

    def execute(self,session,actor,kind,operation,payload=None,pk=None):
        try:
            return self._execute(session,actor,kind,operation,payload,pk)
        except IntegrityError as exc: raise integrity_error(exc) from None
        except SQLAlchemyError: raise BusinessError(500,'PERSISTENCE_ERROR','数据操作失败') from None
        except ValidationError: raise BusinessError(500,'RESPONSE_INVALID','响应数据不合法') from None

    def _execute(self,session,actor,kind,operation,payload,pk):
        from persistence_python.errors import AccessDenied, AuthenticationError
        try:
            action={'check_in':'work:checkin','check_out':'work:checkout','review':'work:review'}.get(operation)
            if kind not in {'schedule','work'}: raise BusinessError(422,'INVALID_OPERATION','不支持的资源')
            if operation not in {'list','get','calendar','summary','create','patch','check_in','check_out','review'}: raise BusinessError(422,'INVALID_OPERATION','不支持的操作')
            require(actor,action or (('caregiver_schedule' if kind=='schedule' else 'work_record')+(':write' if operation in {'create','patch'} else ':read')))
            repo=self.repo; out=s.ScheduleOut if kind=='schedule' else s.WorkOut
            if pk is not None:
                try: pk=TypeAdapter(s.Id).validate_python(pk)
                except ValidationError: raise BusinessError(422,'VALIDATION_ERROR','主键不合法') from None
            if operation=='summary' and kind=='work': return repo.summary(session,actor,request_model(s.MonthQuery,payload))
            if operation in {'list','calendar'}:
                query=request_model(s.ScheduleQuery if kind=='schedule' else s.WorkQuery,payload or {})
                if operation=='calendar' and (kind!='schedule' or query.start_time is None): raise BusinessError(422,'VALIDATION_ERROR','日历需要时间区间')
                items,total=repo.page(session,actor,kind,query)
                return dict(items=[out.model_validate(x).model_dump(mode='json') for x in items],total=total,page=query.page,page_size=query.page_size)
            if operation in {'patch','create','review','check_in','check_out'}: repo.lock(session)
            if operation in {'get','patch','review'}:
                if pk is None: raise BusinessError(422,'VALIDATION_ERROR','缺少主键')
                current=repo.get(session,actor,kind,pk)
                if current is None: raise BusinessError(403,'ACCESS_DENIED','记录不可访问')
                if operation=='get': return out.model_validate(current).model_dump(mode='json')
            if kind=='schedule' and operation in {'create','patch'}:
                changes=request_model(s.ScheduleCreate if operation=='create' else s.SchedulePatch,payload).model_dump(exclude_unset=True)
                if operation=='patch' and current['has_dispatches']: raise BusinessError(409,'SCHEDULE_REFERENCED','有关联派单的班次暂不允许编辑')
                values=request_model(s.ScheduleCreate,changes if operation=='create' else {**{k:current[k] for k in s.ScheduleCreate.model_fields},**changes}).model_dump()
                if repo.overlap(session,actor,values,pk): raise BusinessError(409,'SCHEDULE_OVERLAP','班次时间重叠')
                result=repo.save(session,actor,kind,values if operation=='create' else changes,pk)
            elif kind=='work' and operation in {'review','check_in','check_out'}:
                request=request_model(s.ReviewRequest if operation=='review' else s.CheckRequest,payload)
                if operation=='review':
                    if current['review_status'] != '待审核' or current['check_out_time'] is None:
                        raise BusinessError(409,'WORK_NOT_REVIEWABLE','仅待审核且已签退的工时允许审核')
                    if repo.protected(session,current): raise BusinessError(409,'WORK_PROTECTED','终态订单或已引用工时暂不允许审核变更')
                    if request.approved:
                        end=current['check_out_time']; start=current['check_in_time']
                        if isinstance(end,str): end=datetime.fromisoformat(end)
                        if isinstance(start,str): start=datetime.fromisoformat(start)
                        if end is None or request.effective_minutes*60>(end-start).total_seconds(): raise BusinessError(422,'INVALID_MINUTES','认可分钟超出实际服务时长')
                        if (current['fence_result']!='通过' or not current['check_in_location'] or not current['check_out_location']) and not (request.note or '').strip(): raise BusinessError(422,'REVIEW_NOTE_REQUIRED','异常围栏需审核说明')
                try: result=repo.action(session,actor,operation,request,pk)
                except ValueError: raise BusinessError(409,'WORK_STATE_CONFLICT','重复操作或工时状态冲突') from None
            else: raise BusinessError(422,'INVALID_OPERATION','不支持的操作')
            return out.model_validate(result).model_dump(mode='json')
        except AuthenticationError: raise BusinessError(401,'AUTHENTICATION_REQUIRED','请先登录') from None
        except AccessDenied: raise BusinessError(403,'ACCESS_DENIED','无权执行此操作') from None
