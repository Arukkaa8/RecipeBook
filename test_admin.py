"""V4: роли, миграция, аудит, клавиатурное выделение и SMTP."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import unittest,tempfile,sqlite3
from pathlib import Path
from unittest.mock import patch
from accounts import AccountStore,AuthError,hash_secret,ITERATIONS
from app_controller import AppController
from test_support import verified_register
from admin_window import AdminWindow,RecoveryMailDialog
from credential_store import CredentialStore
from mail_service import MailConfig
from ai_page import BEST_ROLE,MISSING_ROLE
import database as db
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtTest import QTest

class FakeVault:
    def __init__(self):self.data={}
    def get_password(self,s,u):return self.data.get((s,u))
    def set_password(self,s,u,p):self.data[s,u]=p
    def delete_password(self,s,u):self.data.pop((s,u),None)

class AdminTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=AccountStore(self.tmp.name)
        self.uid=verified_register(self.store,"Пользователь","p@example.com","Password123","Password123")
        self.admin_id=self.store.create_first_admin("Администратор","admin@example.com","AdminPass123","AdminPass123")
        self.user=self.store.login("p@example.com","Password123")
        self.admin=self.store.login("admin@example.com","AdminPass123")
    def tearDown(self):
        db.deactivate_account();self.tmp.cleanup()
    def test_role_denies_normal_user_and_bootstrap_once(self):
        self.assertEqual(self.store.user(self.user)["role"],"user")
        with self.assertRaises(AuthError):self.store.admin_users(self.user)
        with self.assertRaises(AuthError):self.store.admin_history(self.user,self.uid)
        with self.assertRaises(AuthError):self.store.create_first_admin("Другой","other@example.com","Password123","Password123")
        with self.assertRaises(AuthError):AdminWindow(AppController(self.store),self.user)
        self.assertEqual(len(self.store.admin_users(self.admin)),2)
        self.store.logout(self.admin)
        with self.assertRaises(AuthError):self.store.admin_users(self.admin)
    def test_audit_and_metadata_only(self):
        db.activate_account(self.store.root,self.uid)
        db.log_operation("Поиск","Приватный поисковый запрос")
        db.deactivate_account()
        users=self.store.admin_users(self.admin,"p@example.com")
        self.assertEqual(users[0]["id"],self.uid);self.assertNotIn("password_hash",users[0])
        history=self.store.admin_history(self.admin,self.uid)
        self.assertTrue(any(x["event"]=="Поиск" for x in history))
        self.assertTrue(any(x["event"]=="Регистрация" for x in history))
        self.assertNotIn("Приватный",str(history));self.assertNotIn("Password123",str(history))
    def test_credential_vault_and_authorization(self):
        cfg=MailConfig("smtp.example.com",465,"SSL","sender@example.com","test-secret","sender@example.com")
        backend=FakeVault();c=AppController(self.store);c.credentials=CredentialStore(self.store.root,backend)
        with self.assertRaises(AuthError):c.configure_recovery(self.user,cfg)
        self.assertIsNone(c.credentials.load())
        self.assertTrue(c.configure_recovery(self.admin,cfg))
        self.assertEqual(CredentialStore(self.store.root,backend).load(),cfg)
        self.assertNotIn(b"test-secret",self.store.path.read_bytes())
        self.assertNotEqual(CredentialStore(Path(self.tmp.name)/"other",backend).load(),cfg)
        c.credentials.clear();self.assertIsNone(c.credentials.load())
    def test_admin_gui_and_result_colors(self):
        c=AppController(self.store);c.start();c.open_book(self.user);w=c.main
        self.assertIsNotNone(db.ACTIVE_USER)
        w.show_ai();page=w.stack.currentWidget();page.products.setText("масло, груша, миндаль, сахар, мука");page.calculate()
        self.assertTrue(page.table.item(0,0).data(BEST_ROLE));self.assertFalse(page.table.item(0,5).data(MISSING_ROLE))
        self.assertTrue(any(page.table.item(i,5).data(MISSING_ROLE) for i in range(1,page.table.rowCount())))
        page.table.selectRow(1);self.app.processEvents();self.assertIn("color:",page.details.text())
        self.assertFalse(page.grab().isNull());c.logout();self.app.processEvents()
        c.open_book(self.admin);self.app.processEvents();self.assertIsInstance(c.main,AdminWindow);self.assertIsNone(db.ACTIVE_USER)
        self.assertEqual(c.main.users.rowCount(),2);c.main.search.setText("p@example.com");self.app.processEvents()
        self.assertEqual(c.main.users.rowCount(),1);self.assertGreater(c.main.history.rowCount(),0)
        c.logout();self.app.processEvents();self.assertIsNotNone(c.auth)
        with self.assertRaises(AuthError):self.store.user(self.admin)
        c.auth.close();self.app.processEvents()
    def test_email_setup_and_recovery_workflow(self):
        c=AppController(self.store);c.credentials=CredentialStore(self.store.root,FakeVault());c.open_book(self.admin)
        d=RecoveryMailDialog(c.main);d.user.setText("sender@example.com");d.password.setText("test-mail-password")
        with patch("admin_window.send_mail") as sender:
            d.save()
            for _ in range(100):
                QTest.qWait(20)
                if d._mail_job is None:break
            self.assertTrue(sender.called);self.assertIn("сохранены",d.msg.text())
        d.close();c.logout();self.app.processEvents();a=c.auth
        a.view("reset");a.reset_email.setText("p@example.com");codes=[]
        with patch("auth_ui.send_recovery",side_effect=lambda cfg,to,code:codes.append((to,code))):
            a.request_code()
            for _ in range(100):
                QTest.qWait(20)
                if a._mail_job is None:break
            self.assertEqual(codes[0][0],"p@example.com");self.assertRegex(codes[0][1],r"^\d{8}$")
        a.code.setText(codes[0][1]);a.new_pass.setText("NewPassword123");a.confirm.setText("NewPassword123")
        with patch.object(QMessageBox,"information"):a.reset()
        a.login_pass.setText("NewPassword123");a.login();self.assertEqual(db.ACTIVE_USER,self.uid)
        c.main.close();self.app.processEvents()

class MigrationTest(unittest.TestCase):
    def test_v3_migration_preserves_credentials(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"accounts.db";salt,digest=hash_secret("OldPassword123")
            with sqlite3.connect(path) as c:
                c.execute("""CREATE TABLE users(id TEXT PRIMARY KEY,name TEXT NOT NULL,email TEXT UNIQUE COLLATE NOCASE,salt TEXT,password_hash TEXT,iterations INTEGER,bio TEXT DEFAULT '',created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
                c.execute("INSERT INTO users(id,name,email,salt,password_hash,iterations) VALUES(?,?,?,?,?,?)",("a"*32,"Старый","old@example.com",salt,digest,ITERATIONS))
            store=AccountStore(temp);s=store.login("old@example.com","OldPassword123")
            self.assertEqual(store.user(s)["role"],"user");self.assertEqual(store.user(s)["id"],"a"*32)
            with store.db() as c:self.assertEqual(c.execute("SELECT password_hash FROM users").fetchone()[0],digest)
if __name__=="__main__":unittest.main(verbosity=2)
