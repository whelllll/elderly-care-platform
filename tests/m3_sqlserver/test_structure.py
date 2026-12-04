"""Explicit opt-in structure tests; no fixtures, logins or business DML."""
import json
import os
from pathlib import Path
import pytest
from .probe import run, SERVER, DATABASE

@pytest.fixture(scope='module')
def evidence():
    if os.environ.get('M3_RUN_READONLY_STRUCTURE') != '1':
        pytest.skip('Explicit read-only structure opt-in required')
    result=run()
    Path('m3_backend/sqlserver_structure_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    assert result['status']=='STRUCTURE_PASS', result
    return result

def test_target_and_integrated_auth(evidence):
    assert evidence['connection']['database_name']==DATABASE
    assert evidence['connection']['server_name'].casefold()==SERVER.casefold()
    assert evidence['connection']['auth_scheme'] in {'NTLM','KERBEROS'}

def test_reflected_m3_columns(evidence):
    assert {k:len(v) for k,v in evidence['orm'].items()}=={'caregiver':6,'caregiver_certificate':9,'caregiver_schedule':6,'work_record':11}
    assert 'dispatch_id' in evidence['orm']['work_record']
    assert 'order_id' not in evidence['orm']['work_record']

def test_relationships(evidence):
    expected={('caregiver','org_id','service_org'),('caregiver_certificate','caregiver_id','caregiver'),('caregiver_certificate','service_id','service_item'),('caregiver_schedule','caregiver_id','caregiver'),('work_record','schedule_id','caregiver_schedule'),('work_record','dispatch_id','dispatch_record')}
    actual={(name,col,f['referred_table']) for name,t in evidence['tables'].items() for f in t['foreign_keys'] for col in f['constrained_columns']}
    assert expected<=actual
    assert evidence['foreign_keys_enabled_trusted']

def test_primary_and_unique_keys(evidence):
    for name,pk in [('caregiver','caregiver_id'),('caregiver_certificate','certificate_id'),('caregiver_schedule','schedule_id'),('work_record','work_id')]:
        assert evidence['tables'][name]['primary_key']['constrained_columns']==[pk]
    assert any(u['column_names']==['caregiver_id','certificate_no'] for u in evidence['tables']['caregiver_certificate']['unique_constraints'])
    assert any(u['column_names']==['dispatch_id'] for u in evidence['tables']['work_record']['unique_constraints'])
