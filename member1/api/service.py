"""复用已有DAO权限、数据范围和写入校验，不创建模型或自行提交。"""
from sqlalchemy import func, or_, select
from persistence_python.errors import AccessDenied
from persistence_python.member1_dao import Member1DAO

ELDER_FIELDS = "elder_id elder_name id_card_no birth_date address community_name guardian_name guardian_phone is_living_alone is_disabled is_low_income archive_status".split()
ASSESSMENT_FIELDS = "assessment_id elder_id scale_type score ability_level assessor_name assessment_date valid_until".split()
PLAN_FIELDS = "plan_id elder_id service_package_name service_frequency start_date end_date responsible_caregiver_id plan_status".split()


def row(obj, fields):
    return {name: getattr(obj, name) for name in fields}


class ElderService:
    def __init__(self):
        self.dao = Member1DAO()

    def list(self, session, actor, *, page, page_size, keyword="", status=None, community_name=""):
        dao = self.dao.elders
        # DAO已有角色和行范围过滤，分页及total使用同一筛选表达式。
        stmt = dao._query(actor)
        c = dao.model.__table__.c
        if keyword:
            stmt = stmt.where(or_(c.elder_name.contains(keyword, autoescape=True), c.id_card_no.contains(keyword, autoescape=True)))
        if status:
            stmt = stmt.where(c.archive_status == status)
        if community_name:
            stmt = stmt.where(c.community_name == community_name)
        total = session.scalar(select(func.count()).select_from(stmt.subquery()))
        objects = session.scalars(stmt.order_by(c.elder_id).offset((page-1)*page_size).limit(page_size))
        items = []
        for obj in objects:
            item = row(obj, ELDER_FIELDS)
            item["id_card_no"] = item["id_card_no"][:3] + "***********" + item["id_card_no"][-4:]
            item["guardian_phone"] = None
            item.pop("address")
            items.append(item)
        return dict(items=items, total=total, page=page, page_size=page_size)

    def detail(self, session, actor, elder_id):
        return row(self.dao.elders.required(session, elder_id, actor), ELDER_FIELDS)

    def related(self, session, actor, elder_id, kind, page, page_size):
        self.dao.elders.required(session, elder_id, actor)
        dao, fields = (self.dao.assessments, ASSESSMENT_FIELDS) if kind == "assessments" else (self.dao.plans, PLAN_FIELDS)
        stmt = dao._query(actor, {"elder_id": elder_id})
        total = session.scalar(select(func.count()).select_from(stmt.subquery()))
        items = [row(obj, fields) for obj in dao.page(session, actor, page=page, size=page_size, filters={"elder_id": elder_id})]
        return dict(items=items, total=total, page=page, page_size=page_size)

    def create(self, session, actor, data):
        values = data.model_dump()
        values["id_card_no"] = values["id_card_no"].upper()
        values["archive_status"] = "正常"
        return row(self.dao.elders.add(session, values, actor), ELDER_FIELDS)

    def update(self, session, actor, elder_id, data):
        return row(self.dao.elders.update(session, elder_id, actor, **data.model_dump()), ELDER_FIELDS)

    def delete(self, session, actor, elder_id):
        self.dao.elders.delete(session, elder_id, actor)
        return {"elder_id": elder_id}

    def create_assessment(self, session, actor, elder_id, data):
        self.dao.elders.required(session, elder_id, actor)
        assessment = self.dao.assessments.add(session, {
            "elder_id": elder_id, **data.model_dump(),
        }, actor)
        return row(assessment, ASSESSMENT_FIELDS)

    def require_assessment(self, session, actor, elder_id, assessment_id):
        self.dao.elders.required(session, elder_id, actor)
        assessment = self.dao.assessments.required(session, assessment_id, actor)
        if assessment.elder_id != elder_id:
            raise AccessDenied("记录不存在或不在当前数据范围。")

    def update_assessment(self, session, actor, elder_id, assessment_id, data):
        self.require_assessment(session, actor, elder_id, assessment_id)
        assessment = self.dao.assessments.update(session, assessment_id, actor, **data.model_dump())
        return row(assessment, ASSESSMENT_FIELDS)

    def delete_assessment(self, session, actor, elder_id, assessment_id):
        self.require_assessment(session, actor, elder_id, assessment_id)
        self.dao.assessments.delete(session, assessment_id, actor)
        return {"assessment_id": assessment_id}
