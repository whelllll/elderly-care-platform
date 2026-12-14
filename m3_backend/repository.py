from sqlalchemy import select, func, or_
from persistence_python.base_dao import BaseDAO
from persistence_python.permissions import require

class Repository:
    """Uses reflected ORM only after the common backend initializes it."""
    def dao(self, kind):
        return BaseDAO('caregiver' if kind == 'caregiver' else 'caregiver_certificate')

    def statement(self, kind, actor, query):
        dao = self.dao(kind)
        c = dao.model.__table__.c
        stmt = dao._query(actor)
        filters = query.model_dump(exclude={'page', 'page_size'}, exclude_none=True)
        for key, value in filters.items():
            if key == 'keyword':
                stmt = stmt.where(or_(c.caregiver_name.contains(value, autoescape=True),
                                      c.phone.contains(value, autoescape=True)))
            elif key == 'certificate_no':
                stmt = stmt.where(c.certificate_no.contains(value, autoescape=True))
            else:
                stmt = stmt.where(c[key] == value)
        return stmt

    def page(self, session, actor, kind, query):
        stmt = self.statement(kind, actor, query)
        total = session.scalar(select(func.count()).select_from(stmt.subquery()))
        dao = self.dao(kind)
        key = dao.model.__table__.c['caregiver_id' if kind == 'caregiver' else 'certificate_id']
        rows = session.scalars(stmt.order_by(key).offset((query.page-1)*query.page_size).limit(query.page_size))
        return [self.present(session, kind, row) for row in rows], total

    def present(self, session, kind, row):
        from persistence_python.models import Caregiver, ServiceItem, ServiceOrg
        data = {c.name: getattr(row, c.name) for c in row.__table__.c}
        if kind == 'caregiver':
            data['org_name'] = session.scalar(select(ServiceOrg.org_name).where(ServiceOrg.org_id == row.org_id))
        else:
            data['caregiver_name'] = session.scalar(select(Caregiver.caregiver_name).where(Caregiver.caregiver_id == row.caregiver_id))
            data['service_name'] = session.scalar(select(ServiceItem.service_name).where(ServiceItem.service_id == row.service_id))
        return data

    def get(self, session, actor, kind, pk):
        row = self.dao(kind).get(session, pk, actor)
        return None if row is None else self.present(session, kind, row)

    def duplicate(self, session, actor, values, pk=None):
        dao = self.dao('certificate')
        c = dao.model.__table__.c
        stmt = dao._query(actor).where(c.caregiver_id == values['caregiver_id'], c.certificate_no == values['certificate_no'])
        if pk is not None:
            stmt = stmt.where(c.certificate_id != pk)
        return session.scalar(stmt.limit(1)) is not None

    def save(self, session, actor, kind, changes, pk=None):
        dao = self.dao(kind)
        row = dao.add(session, changes, actor) if pk is None else dao.update(session, pk, actor, **changes)
        return self.present(session, kind, row)
