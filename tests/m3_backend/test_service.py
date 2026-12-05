from unittest.mock import Mock
import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from persistence_python.permissions import Principal
from m3_backend.schemas import CaregiverCreate, CertificateCreate, CaregiverQuery
from m3_backend.service import M3Service, BusinessError

ACTOR = Principal(1, 'manager', 'ORG_MANAGER', org_id=1)
CG = dict(caregiver_id=1, caregiver_name='张三', org_id=1, phone='010-123', service_area='社区', employment_status='在岗')
CERT = dict(certificate_id=1, caregiver_id=1, certificate_no='A', certificate_type='护理', service_id=1, qualification_level='初级', valid_from='2026-01-01', valid_to='2026-12-31', certificate_status='有效')

@pytest.mark.parametrize('field,value', [('org_id', True), ('org_id', '1'), ('phone', ' '), ('caregiver_name', 'x'*51), ('employment_status', '未知'), ('role_code', 'SYS_ADMIN')])
def test_invalid_caregiver(field, value):
    data = {k:v for k,v in CG.items() if k != 'caregiver_id'}
    data[field] = value
    with pytest.raises(ValidationError):
        CaregiverCreate.model_validate(data)

@pytest.mark.parametrize('values', [dict(page=0), dict(page=True), dict(page_size=201), dict(org_id=-1)])
def test_invalid_query(values):
    with pytest.raises(ValidationError):
        CaregiverQuery.model_validate(values)

@pytest.mark.parametrize('actor,status', [(None,401), (Principal(2,'elder','ELDER',elder_id=1),403), (Principal(3,'cg','CAREGIVER',caregiver_id=1),403)])
def test_permission(actor,status):
    repo = Mock()
    with pytest.raises(BusinessError) as error:
        M3Service(repo).execute(None,actor,'caregiver','create',CG)
    assert error.value.status_code == status
    repo.save.assert_not_called()

def test_page_serialization():
    repo = Mock()
    repo.page.return_value = ([CG], 21)
    result = M3Service(repo).execute(None,ACTOR,'caregiver','list',dict(page=2,page_size=10))
    assert result['total'] == 21 and result['page'] == 2
    assert result['items'][0]['caregiver_name'] == '张三'
    assert repo.page.call_args.args[-1].page == 2

def test_patch_whitelist_and_merged_dates():
    repo = Mock()
    repo.get.return_value = CERT
    repo.duplicate.return_value = False
    with pytest.raises(BusinessError) as error:
        M3Service(repo).execute(None,ACTOR,'certificate','patch',dict(valid_to='2025-01-01'),1)
    assert error.value.status_code == 422
    repo.save.assert_not_called()
    repo.get.return_value = CG
    repo.save.return_value = {**CG,'phone':'123'}
    M3Service(repo).execute(None,ACTOR,'caregiver','patch',dict(phone='123'),1)
    assert repo.save.call_args.args[-2] == {'phone':'123'}

@pytest.mark.parametrize('payload', [{}, {'phone':None}, {'caregiver_id':2}, {'role_code':'SYS_ADMIN'}])
def test_invalid_patch(payload):
    repo = Mock(); repo.get.return_value = CG
    with pytest.raises(BusinessError) as error:
        M3Service(repo).execute(None,ACTOR,'caregiver','patch',payload,1)
    assert error.value.status_code == 422

def test_duplicate():
    repo = Mock(); repo.duplicate.return_value = True
    with pytest.raises(BusinessError) as error:
        M3Service(repo).execute(None,ACTOR,'certificate','create',{k:v for k,v in CERT.items() if k!='certificate_id'})
    assert error.value.status_code == 409
    repo.save.assert_not_called()

@pytest.mark.parametrize('exception,status', [(IntegrityError('secret SQL',{},Exception('secret')),500),(SQLAlchemyError('secret SQL'),500)])
def test_sanitize(exception,status):
    repo=Mock(); repo.save.side_effect=exception
    with pytest.raises(BusinessError) as error:
        M3Service(repo).execute(None,ACTOR,'caregiver','create',{k:v for k,v in CG.items() if k!='caregiver_id'})
    assert error.value.status_code == status
    assert 'secret' not in str(error.value.body)

def test_not_found():
    repo=Mock(); repo.get.return_value=None
    with pytest.raises(BusinessError) as error:
        M3Service(repo).execute(None,ACTOR,'caregiver','get',pk=1)
    assert error.value.status_code==404

def test_create_defaults():
    repo=Mock(); repo.save.return_value=CG
    data={k:v for k,v in CG.items() if k not in {'caregiver_id','employment_status'}}
    M3Service(repo).execute(None,ACTOR,'caregiver','create',data)
    assert repo.save.call_args.args[-2]['employment_status']=='在岗'

def test_repository_count_and_rows_share_statement():
    from types import SimpleNamespace
    from sqlalchemy import Table, Column, Integer, String, MetaData, select
    from sqlalchemy.dialects import mssql
    from m3_backend.repository import Repository
    table=Table('caregiver',MetaData(),Column('caregiver_id',Integer,primary_key=True),Column('org_id',Integer),Column('caregiver_name',String),Column('phone',String),Column('service_area',String),Column('employment_status',String))
    repo=Repository()
    repo.dao=Mock(return_value=SimpleNamespace(model=SimpleNamespace(__table__=table),_query=lambda actor:select(table).where(table.c.org_id==actor.org_id)))
    session=Mock(); session.scalar.return_value=0; session.scalars.return_value=[]
    query=CaregiverQuery(keyword="%_' OR 1=1",org_id=1,employment_status='在岗')
    assert repo.page(session,ACTOR,'caregiver',query)==([],0)
    count=session.scalar.call_args.args[0]
    rows=session.scalars.call_args.args[0]
    assert count.get_final_froms()[0].element.compare(rows.limit(None).offset(None).order_by(None))
    compiled=rows.compile(dialect=mssql.dialect())
    assert "OR 1=1" not in str(compiled)
    assert any("/%" in str(v) for v in compiled.params.values())
