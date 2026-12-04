"""Read-only, fixed-target SQL Server evidence probe. Never initializes accounts."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import pyodbc
import sqlalchemy
from sqlalchemy import inspect, text
from sqlalchemy.engine import URL
from persistence_python.db import Database
from persistence_python.models import prepare_models, Caregiver, CaregiverCertificate, CaregiverSchedule, WorkRecord

SERVER = r'LAPTOP-5SQMJQQD\SQLEXPRESS'
DATABASE = 'M1_Integration_Test_ElderCare'
TABLES = (Caregiver, CaregiverCertificate, CaregiverSchedule, WorkRecord)


def connection_string():
    # No env fallback, SQL login, arbitrary server/database or user-supplied URL.
    return (f'DRIVER={{ODBC Driver 18 for SQL Server}};SERVER={SERVER};DATABASE={DATABASE};'
            'Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;'
            'APP=M3_ReadOnly_Structure_Probe;Connection Timeout=5;')


def run():
    report = dict(timestamp=datetime.now(timezone.utc).isoformat(), target_server=SERVER,
                  target_database=DATABASE, sqlalchemy=sqlalchemy.__version__, pyodbc=pyodbc.version,
                  mode='structure_only', business_queries='NOT_RUN: baseline acceptance and authenticated identity pending',
                  http='NOT_RUN', writes='NOT_RUN')
    db = None
    try:
        url = URL.create('mssql+pyodbc', host=SERVER, database=DATABASE, query={'driver':'ODBC Driver 18 for SQL Server', 'Trusted_Connection':'yes', 'Encrypt':'yes', 'TrustServerCertificate':'yes', 'APP':'M3_ReadOnly_Structure_Probe'})
        db = Database(url)
        # SQL_ATTR_ACCESS_MODE=READ_ONLY is an additional driver hint, not a security boundary.
        # This probe issues only metadata SELECTs and ORM reflection. It never opens a write UoW.
        from sqlalchemy import event
        @event.listens_for(db.engine, 'do_connect')
        def configure_connect(dialect, conn_rec, cargs, cparams):
            cparams['timeout'] = 5
            cparams['attrs_before'] = {101: 1}

        with db.engine.connect() as connection:
            actual = connection.execute(text("SELECT DB_NAME() AS database_name, CONVERT(nvarchar(128),SERVERPROPERTY('ServerName')) AS server_name, CONVERT(nvarchar(128),SERVERPROPERTY('ProductVersion')) AS product_version, CONVERT(nvarchar(128),CONNECTIONPROPERTY('auth_scheme')) AS auth_scheme")).mappings().one()
            report['connection'] = dict(actual)
            if actual['database_name'] != DATABASE or actual['server_name'].casefold() != SERVER.casefold():
                raise RuntimeError('TARGET_MISMATCH')
            if actual['auth_scheme'] not in {'NTLM', 'KERBEROS'}:
                raise RuntimeError('INTEGRATED_AUTH_NOT_VERIFIED')
            inspector = inspect(connection)
            report['tables'] = {}
            for model in TABLES:
                name = model.__tablename__
                columns = inspector.get_columns(name, schema='dbo')
                report['tables'][name] = dict(columns=[dict(name=c['name'], type=str(c['type']), nullable=c['nullable'], identity=bool(c.get('identity'))) for c in columns], primary_key=inspector.get_pk_constraint(name,schema='dbo'), foreign_keys=inspector.get_foreign_keys(name,schema='dbo'), unique_constraints=[dict(name=i['name'],column_names=i['column_names']) for i in inspector.get_indexes(name,schema='dbo') if i['unique']])
            report['constraints'] = [dict(r) for r in connection.execute(text("SELECT OBJECT_NAME(parent_object_id) AS table_name, name, is_disabled, is_not_trusted FROM sys.foreign_keys WHERE parent_object_id IN (OBJECT_ID('dbo.caregiver'),OBJECT_ID('dbo.caregiver_certificate'),OBJECT_ID('dbo.caregiver_schedule'),OBJECT_ID('dbo.work_record'))")).mappings()]
            connection.rollback()
        # Use the existing DeferredReflection path. No B3 account initialization/login.
        prepare_models(db.engine)
        report['orm'] = {m.__tablename__: [c.name for c in inspect(m).columns] for m in TABLES}
        expected = {'caregiver':6,'caregiver_certificate':9,'caregiver_schedule':6,'work_record':11}
        report['column_counts_match'] = all(len(report['orm'][k])==v for k,v in expected.items())
        report['foreign_keys_enabled_trusted'] = all(not c['is_disabled'] and not c['is_not_trusted'] for c in report['constraints'])
        report['status'] = 'STRUCTURE_PASS' if report['column_counts_match'] and report['foreign_keys_enabled_trusted'] else 'STRUCTURE_REVIEW_REQUIRED' 
    except Exception as exc:
        # Avoid raw ODBC messages, connection strings or SQL in published evidence.
        report['status'] = 'BLOCKED'
        report['error_type'] = type(exc).__name__
        orig = getattr(exc, 'orig', exc)
        args = getattr(orig, 'args', ())
        report['sqlstate'] = args[0] if args and isinstance(args[0], str) and len(args[0]) == 5 else None
        if isinstance(exc, RuntimeError):
            report['reason'] = str(exc)
    finally:
        if db is not None:
            db.close()
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    report = run()
    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    raise SystemExit(0 if report['status']=='STRUCTURE_PASS' else 2)
