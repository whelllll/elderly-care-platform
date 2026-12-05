from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from persistence_python.errors import AccessDenied, AuthenticationError
from persistence_python.permissions import require
from . import schemas as s
from .repository import Repository

class BusinessError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status_code = status
        self.body = dict(code=code, message=message, details=None)

def request_model(model, value):
    try:
        return model.model_validate(value)
    except ValidationError:
        raise BusinessError(422, 'VALIDATION_ERROR', '请求字段、类型或有效期不合法') from None


def integrity_error(exc):
    # Only known named constraints are classified. Never return driver text.
    text = str(exc.orig)
    if 'UQ_M3_certificate_caregiver_no' in text:
        return BusinessError(409, 'DUPLICATE_CERTIFICATE', '证书号码重复')
    if any(name in text for name in ('CK_M3_caregiver_employment_status_enum', 'CK_M3_caregiver_certificate_certificate_status_enum', 'CK_M3_caregiver_certificate_valid_dates', 'FK_M3_caregiver_certificate_caregiver_id', 'CK_M3_caregiver_schedule_schedule_status_enum', 'CK_M3_caregiver_schedule_time_range', 'CK_M3_caregiver_schedule_positive_capacity', 'FK_M3_caregiver_schedule_caregiver_id', 'CK_M3_work_record_fence_result_enum', 'CK_M3_work_record_review_status_enum', 'CK_M3_work_record_checkout', 'CK_M3_work_record_checkout_location', 'CK_M3_work_record_minutes', 'CK_M3_work_record_review_ready', 'CK_M3_work_record_abnormal_note', 'FK_M3_work_record_schedule_id', 'FK_M3_caregiver_org_id', 'FK_M3_caregiver_certificate_service_id', 'FK_M3_work_record_dispatch_id')):
        return BusinessError(422, 'INVALID_RELATION_OR_VALUE', '关联对象或字段值不合法')
    return BusinessError(500, 'PERSISTENCE_ERROR', '数据操作失败')


class M3Service:
    """actor MUST be supplied by common server Session. Caller owns commit/rollback.

    Let BusinessError escape the transaction context before converting to HTTP.
    Commit-time SQL errors must also be sanitized by the common HTTP boundary.
    """
    def __init__(self, repository=None):
        self.repository = repository or Repository()

    def execute(self, session, actor, kind, operation, payload=None, pk=None):
        try:
            if kind not in {'caregiver', 'certificate'} or operation not in {'list', 'get', 'create', 'patch'}:
                raise BusinessError(422, 'INVALID_OPERATION', '不支持的业务操作')
            table = 'caregiver' if kind == 'caregiver' else 'caregiver_certificate'
            require(actor, table + (':read' if operation in {'list', 'get'} else ':write'))
            caregiver = kind == 'caregiver'
            out = s.CaregiverOut if caregiver else s.CertificateOut
            repo = self.repository
            if operation == 'list':
                query = request_model(s.CaregiverQuery if caregiver else s.CertificateQuery, payload or {})
                items, total = repo.page(session, actor, kind, query)
                return (s.CaregiverPage if caregiver else s.CertificatePage)(items=items, total=total, page=query.page, page_size=query.page_size).model_dump(mode='json')
            if operation in {'get', 'patch'}:
                from pydantic import TypeAdapter
                try:
                    pk = TypeAdapter(s.Id).validate_python(pk)
                except ValidationError:
                    raise BusinessError(422, 'VALIDATION_ERROR', '主键不合法') from None
                current = repo.get(session, actor, kind, pk)
                if current is None:
                    raise BusinessError(404, 'NOT_FOUND', '记录不存在或不可访问')
                if operation == 'get':
                    return out.model_validate(current).model_dump(mode='json')
            create = s.CaregiverCreate if caregiver else s.CertificateCreate
            model = create if operation == 'create' else (s.CaregiverPatch if caregiver else s.CertificatePatch)
            changes = request_model(model, payload).model_dump(exclude_unset=True)
            merged = changes if operation == 'create' else {**{k: current[k] for k in create.model_fields}, **changes}
            validated = request_model(create, merged).model_dump()
            if not caregiver and repo.duplicate(session, actor, validated, pk):
                raise BusinessError(409, 'DUPLICATE_CERTIFICATE', '该护工已登记此证书号码')
            saved = repo.save(session, actor, kind, validated if operation == 'create' else changes, pk)
            return out.model_validate(saved).model_dump(mode='json')
        except BusinessError:
            raise
        except AuthenticationError:
            raise BusinessError(401, 'UNAUTHENTICATED', '请先登录') from None
        except AccessDenied:
            raise BusinessError(403, 'FORBIDDEN', '无权执行此操作') from None
        except ValidationError:
            raise BusinessError(500, 'RESPONSE_INVALID', '响应数据不合法') from None
        except IntegrityError as exc:
            raise integrity_error(exc) from None
        except SQLAlchemyError:
            raise BusinessError(500, 'PERSISTENCE_ERROR', '数据操作失败') from None
