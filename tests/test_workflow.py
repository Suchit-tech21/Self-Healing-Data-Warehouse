import os
import tempfile
import unittest
import pandas as pd
import app

class ApprovalWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        app.DB_PATH = os.path.join(self.tmp.name, 'test.db')
        app.init_db()
        self.csv = os.path.join(self.tmp.name, 'sales.csv')
        pd.DataFrame([
            {'customer_id': 1, 'customer_name': 'A', 'product': 'Book', 'quantity': 2, 'price': 10},
            {'customer_id': 2, 'customer_name': None, 'product': 'Pen', 'quantity': -1, 'price': 5},
            {'customer_id': 3, 'customer_name': 'C', 'product': 'Bag', 'quantity': 3, 'price': 12},
            {'customer_id': 4, 'customer_name': 'D', 'product': 'Cup', 'quantity': 1, 'price': 8},
            {'customer_id': 5, 'customer_name': 'E', 'product': 'Lamp', 'quantity': 4, 'price': 15},
            {'customer_id': 6, 'customer_name': 'F', 'product': 'Desk', 'quantity': 2, 'price': 30},
        ]).to_csv(self.csv, index=False)

    def tearDown(self): self.tmp.cleanup()

    def test_no_warehouse_write_before_approval(self):
        proposal = app.run_pipeline(self.csv)
        con = app.db()
        self.assertEqual(con.execute('SELECT COUNT(*) FROM warehouse').fetchone()[0], 0)
        self.assertEqual(con.execute('SELECT status FROM runs WHERE id=?', (proposal['run_id'],)).fetchone()[0], 'AWAITING_APPROVAL')
        con.close()

    def test_approve_loads_and_creates_lineage(self):
        proposal = app.run_pipeline(self.csv)
        result = app.approve_run(proposal['run_id'])
        con = app.db()
        self.assertGreater(result['loaded'], 0)
        self.assertEqual(con.execute('SELECT COUNT(*) FROM lineage WHERE run_id=?', (proposal['run_id'],)).fetchone()[0], result['loaded'])
        self.assertEqual(con.execute('SELECT status FROM runs WHERE id=?', (proposal['run_id'],)).fetchone()[0], 'COMPLETED')
        con.close()

    def test_reject_does_not_load(self):
        proposal = app.run_pipeline(self.csv)
        app.reject_run(proposal['run_id'])
        con = app.db()
        self.assertEqual(con.execute('SELECT COUNT(*) FROM warehouse').fetchone()[0], 0)
        self.assertEqual(con.execute('SELECT status FROM runs WHERE id=?', (proposal['run_id'],)).fetchone()[0], 'REJECTED')
        con.close()


    def test_operational_tables_created(self):
        con=app.db()
        tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        con.close()
        self.assertTrue({'schedules','retry_attempts','audit_log','lineage'}.issubset(tables))
        self.assertNotIn('users', tables)

    def test_backup_creates_database_copy(self):
        path=app.create_backup()
        self.assertTrue(os.path.isfile(path))
        self.assertGreater(os.path.getsize(path),0)

    def test_rollback_removes_run_records(self):
        proposal = app.run_pipeline(self.csv)
        app.approve_run(proposal['run_id'])
        app.rollback_run(proposal['run_id'])
        con=app.db(); self.assertEqual(con.execute('SELECT COUNT(*) FROM warehouse').fetchone()[0],0); self.assertEqual(con.execute('SELECT status FROM runs WHERE id=?',(proposal['run_id'],)).fetchone()[0],'ROLLED_BACK'); con.close()

if __name__ == '__main__': unittest.main()

class SmartMarkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        app.DB_PATH = os.path.join(self.tmp.name, 'smartmark.db')
        app.init_db()

    def tearDown(self):
        self.tmp.cleanup()

    def test_marksheet_parser_extracts_common_fields(self):
        from marksheet_intelligence import parse_marksheet
        text='''Student Name: Rahul Sharma
Roll No: 101
Class: 10 A
Division: A
Mathematics 85/100
Science: 92/100
English 78/100
Total: 255
Percentage: 85%\nResult: PASS'''
        result=parse_marksheet(text,'rahul.jpg')
        self.assertEqual(result['student_name'],'Rahul Sharma')
        self.assertEqual(result['roll_number'],'101')
        self.assertEqual(result['subjects'],{'Mathematics':85,'Science':92,'English':78})
        self.assertEqual(result['total'],255)
        self.assertTrue(result['review_required'])

    def test_marksheet_tables_created(self):
        con=app.db()
        tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        con.close()
        self.assertTrue({'marksheet_batches','marksheet_records'}.issubset(tables))

    def test_excel_export_creates_workbook(self):
        if __import__('importlib').util.find_spec('openpyxl') is None:
            self.skipTest('openpyxl not installed')
        old_base=app.BASE_DIR
        app.BASE_DIR=self.tmp.name
        try:
            handler=app.SHDWHandler.__new__(app.SHDWHandler)
            captured={}
            handler.send_file_download=lambda path, content_type: captured.update(path=path,content_type=content_type)
            handler.export_marksheet_excel([
                {'roll_number':'101','student_name':'Rahul Sharma','class':'10','division':'A',
                 'subjects':{'Mathematics':85,'Science':92},'total':177,'percentage':88.5,'result':'PASS','source_file':'rahul.png'}
            ],'Class_10_A')
            self.assertTrue(os.path.isfile(captured['path']))
            from openpyxl import load_workbook
            wb=load_workbook(captured['path'],data_only=True)
            ws=wb['Student Results']
            self.assertEqual(ws['B2'].value,'Rahul Sharma')
            self.assertEqual(ws['G2'].value,177)
        finally:
            app.BASE_DIR=old_base
