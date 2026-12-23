"""Тесты аккаунтов, сессий, восстановления, SMTP и новых разделов."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import unittest,tempfile,sqlite3,smtplib
from pathlib import Path
from unittest.mock import patch,MagicMock
from accounts import AccountStore,AuthError,Session
from app_controller import AppController
from test_support import verified_register
from mail_service import MailConfig,MailError,send_mail,send_recovery
from reporting import report_book,report_analysis,report_bytes
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtCore import QTimer,QEventLoop
from main import MainWindow
import database as db
from extras import set_rating,shopping_add,shopping_list

class AccountsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=AccountStore(self.temp.name)
        self.uid=verified_register(self.store,"Анна","a@example.com","Password1","Password1")
    def tearDown(self):
        db.deactivate_account();self.temp.cleanup()
    def login(self):return self.store.login("a@example.com","Password1")
    def test_registration_and_hash(self):
        with self.assertRaises(AuthError):self.store.request_registration("A@example.com",lambda *_:None)
        for bad in [("","new@example.com","Password1","Password1"),("Б","bad","Password1","Password1"),("Б","b@example.com","short","short"),("Б","b@example.com","Password1","Password2")]:
            with self.assertRaises(AuthError):self.store.register(*bad)
        verified_register(self.store,"Б","b@example.com","Password1","Password1")
        with self.store.db() as c: rows=c.execute("SELECT salt,password_hash,iterations FROM users").fetchall()
        self.assertNotEqual(rows[0]["salt"],rows[1]["salt"]);self.assertNotEqual(rows[0]["password_hash"],rows[1]["password_hash"])
        self.assertTrue(all(r["iterations"]==600000 and r["password_hash"]!="Password1" for r in rows))
    def test_login_limits(self):
        for _ in range(5):
            with self.assertRaisesRegex(AuthError,"Неверная"):self.store.login("a@example.com","wrong")
        with self.assertRaisesRegex(AuthError,"Слишком много"):self.login()
        with self.assertRaises(AuthError):self.store.login("nobody@example.com","wrong")
        with self.store.db() as c:c.execute("UPDATE login_limits SET blocked_until=0 WHERE email=?",("a@example.com",))
        self.assertEqual(self.store.user(self.login())["id"],self.uid)
    def test_profile_and_change_password(self):
        s=self.login();other=self.login()
        with self.assertRaises(AuthError):self.store.update_profile(s,"Анна","new@example.com","О себе","wrong")
        self.store.update_profile(s,"Аня","new@example.com","Люблю пасту","Password1")
        self.assertEqual(self.store.user(s)["email"],"new@example.com")
        self.assertEqual(self.store.user(s)["bio"],"Люблю пасту")
        with self.assertRaises(AuthError):self.store.change_password(s,"wrong","Password2","Password2")
        self.store.change_password(s,"Password1","Password2","Password2")
        with self.assertRaises(AuthError):self.store.user(other)
        with self.assertRaises(AuthError):self.store.login("new@example.com","Password1")
        self.assertEqual(self.store.user(self.store.login("new@example.com","Password2"))["name"],"Аня")
    def test_recovery_single_use(self):
        session=self.login();messages=[]
        self.store.request_reset("a@example.com",lambda mail,code:messages.append((mail,code)))
        code=messages[0][1];self.assertRegex(code,r"^\d{8}$")
        with self.store.db() as c:self.assertNotEqual(c.execute("SELECT code_hash FROM reset_codes").fetchone()[0],code)
        with self.assertRaises(AuthError):self.store.request_reset("a@example.com",lambda *_:None)
        with self.assertRaises(AuthError):self.store.reset_password("a@example.com","x","Password2","Password2")
        self.store.reset_password("a@example.com",code,"Password2","Password2")
        with self.assertRaises(AuthError):self.store.reset_password("a@example.com",code,"Password3","Password3")
        with self.assertRaises(AuthError):self.store.user(session)
        self.assertEqual(self.store.user(self.store.login("a@example.com","Password2"))["id"],self.uid)
    def test_recovery_expiry_attempts_failure(self):
        messages=[];self.store.request_reset("a@example.com",lambda m,c:messages.append(c))
        for _ in range(5):
            with self.assertRaises(AuthError):self.store.reset_password("a@example.com","incorrect","Password2","Password2")
        with self.assertRaisesRegex(AuthError,"истёк"):self.store.reset_password("a@example.com",messages[-1],"Password2","Password2")
        with self.store.db() as c:c.execute("DELETE FROM recovery_limits")
        self.store.request_reset("a@example.com",lambda m,c:messages.append(c))
        with self.store.db() as c:c.execute("UPDATE reset_codes SET expires_at=0");c.execute("DELETE FROM recovery_limits")
        with self.assertRaises(AuthError):self.store.reset_password("a@example.com",messages[-1],"Password2","Password2")
        def fail(*_):raise MailError("Ошибка сервера")
        with self.assertRaises(MailError):self.store.request_reset("a@example.com",fail)
        with self.store.db() as c:self.assertEqual(c.execute("SELECT count(*) FROM reset_codes").fetchone()[0],0)
        self.store.request_reset("nobody@example.com",lambda *_:self.fail("Незарегистрированный адрес"))
    def test_isolation_and_history(self):
        s=self.login();db.activate_account(self.store.root,self.store.user(s)["id"])
        set_rating(1,5);shopping_add(["яблоко"]);db.log_operation("Поиск","ТОМАТЫ")
        rows=db.search_recipes(query="тыквенный");self.assertEqual(len(rows),1)
        from recommender import rank_recipes
        results=rank_recipes(db.get_all_recipes(),"помидоры, макароны, базилик",30)
        aid=db.save_analysis("томаты",30,"Любая",(60,25,15,0),results)
        self.assertEqual(db.get_analysis(aid)["best_title"],results[0]["recipe"]["title"])
        self.assertTrue(db.list_operations("томаты"))
        user=self.store.user(s)
        for fmt in ("PDF","CSV","TXT","HTML"):
            data=report_bytes(report_analysis(user,aid),fmt);self.assertGreater(len(data),100)
            if fmt=="PDF":self.assertTrue(data.startswith(b"%PDF"))
        uid2=verified_register(self.store,"Б","b@example.com","Password1","Password1")
        self.store.logout(s);db.activate_account(self.store.root,uid2)
        self.assertNotEqual(db.get_recipe(1)["rating"],5);self.assertFalse(shopping_list());self.assertFalse(db.list_analyses())
        with self.assertRaises(AuthError):self.store.user(s)
        db.activate_account(self.store.root,self.uid)
        self.assertEqual(db.get_recipe(1)["rating"],5);self.assertTrue(shopping_list())
        self.assertEqual(len(db.list_analyses()),1)
    def test_gui_lifecycle(self):
        controller=AppController(self.store);controller.start();self.app.processEvents()
        a=controller.auth;a.login_email.setText("a@example.com");a.login_pass.setText("Password1");a.login()
        w=controller.main;self.assertIsNotNone(w);self.assertEqual(db.ACTIVE_USER,self.uid);self.app.processEvents()
        try:
            for section in ("Профиль","История операций","Отчёты","ИИ-подбор"):
                w.navigate(section);self.app.processEvents();self.assertEqual(w.section,section)
            page=w.stack.currentWidget();page.products.setText("макароны, томаты, базилик");page.calculate()
            self.assertTrue(db.list_analyses());aid=db.list_analyses()[0]["id"]
            w.open_reports(aid);page=w.stack.currentWidget();self.assertEqual(page.select.currentData(),aid)
            path=Path(self.temp.name)/"report.pdf"
            with patch("account_pages.QFileDialog.getSaveFileName",return_value=(str(path),"PDF")):page.save()
            self.assertTrue(path.read_bytes().startswith(b"%PDF"))
            self.assertTrue(db.list_operations(action="Экспорт отчёта"))
            token=w.session
            controller.logout();self.app.processEvents()
            self.assertIsNotNone(controller.auth);self.assertIsNone(db.ACTIVE_USER)
            with self.assertRaises(AuthError):self.store.user(token)
            with self.assertRaises(AuthError):MainWindow(controller,token)
        finally:
            if controller.main:controller.main.close()
            if controller.auth:controller.auth.close()
            self.app.processEvents()

class MailTests(unittest.TestCase):
    def setUp(self):self.config=MailConfig("smtp.example.com",465,"SSL","sender@example.com","test-only","sender@example.com")
    def test_ssl_attachment(self):
        with patch("mail_service.smtplib.SMTP_SSL") as cls:
            smtp=cls.return_value.__enter__.return_value;smtp.send_message.return_value={}
            send_mail(self.config,"a@example.com","Отчёт","Здравствуйте",b"%PDF","test.pdf")
            msg=smtp.send_message.call_args.args[0]
            self.assertEqual(msg["To"],"a@example.com");self.assertEqual(next(msg.iter_attachments()).get_payload(decode=True),b"%PDF")
            smtp.login.assert_called_once_with("sender@example.com","test-only")
    def test_starttls_recovery_and_failure(self):
        cfg=MailConfig("smtp.example.com",587,"STARTTLS","sender@example.com","test-only","sender@example.com")
        with patch("mail_service.smtplib.SMTP") as cls:
            smtp=cls.return_value.__enter__.return_value;smtp.send_message.return_value={}
            send_recovery(cfg,"a@example.com","12345678");smtp.starttls.assert_called_once()
            self.assertIn("12345678",smtp.send_message.call_args.args[0].get_content())
            smtp.send_message.side_effect=smtplib.SMTPException("failed")
            with self.assertRaises(MailError):send_recovery(cfg,"a@example.com","12345678")
        with self.assertRaises(AuthError):send_mail(cfg,"invalid","Тест","Тест")
if __name__=="__main__":unittest.main(verbosity=2)
