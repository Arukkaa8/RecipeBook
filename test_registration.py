"""V4.1: обязательный одноразовый код, тестовая доставка и миграция."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import unittest,tempfile
from unittest.mock import patch
from accounts import AccountStore,AuthError
from app_controller import AppController
from mail_service import MailConfig,MailError,send_registration
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtTest import QTest
from test_support import verified_register

class RegistrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=AccountStore(self.tmp.name)
        self.email="new@example.com";self.password="Password123";self.codes=[]
    def tearDown(self):self.tmp.cleanup()
    def issue(self,email=None):
        self.store.request_registration(email or self.email,lambda e,c:self.codes.append((e,c)))
        return self.codes[-1][1]
    def register(self,code,email=None):return self.store.register("Новый",email or self.email,self.password,self.password,code)
    def test_no_account_without_code_and_one_use(self):
        with self.assertRaises(AuthError):self.register("")
        code=self.issue()
        with self.store.db() as c:
            row=c.execute("SELECT code_hash FROM registration_codes").fetchone()
            self.assertNotEqual(row[0],code)
            self.assertEqual(c.execute("SELECT count(*) FROM users").fetchone()[0],0)
        with self.assertRaises(AuthError):self.register(code,"other@example.com")
        uid=self.register(code)
        self.assertEqual(self.store.user(self.store.login(self.email,self.password))["id"],uid)
        with self.assertRaises(AuthError):self.register(code)
        with self.store.db() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM registration_codes").fetchone()[0],0)
            self.assertTrue(c.execute("SELECT 1 FROM account_audit WHERE event='Почта подтверждена'").fetchone())
    def test_wrong_code_limit(self):
        code=self.issue();wrong="00000000" if code!="00000000" else "11111111"
        for _ in range(5):
            with self.assertRaisesRegex(AuthError,"Неверный"):self.register(wrong)
        with self.assertRaisesRegex(AuthError,"недействителен"):self.register(code)
        with self.store.db() as c:self.assertEqual(c.execute("SELECT count(*) FROM users").fetchone()[0],0)
    def test_cooldown_expired_and_resend(self):
        code=self.issue()
        with self.assertRaisesRegex(AuthError,"60 секунд"):self.issue()
        with self.store.db() as c:c.execute("UPDATE registration_codes SET expires_at=0,sent_at=0")
        with self.assertRaises(AuthError):self.register(code)
        new=self.issue();self.register(new)
    def test_failed_delivery_and_recovery_separation(self):
        def fails(e,c):
            self.codes.append((e,c));raise MailError("SMTP не подключён")
        with self.assertRaises(MailError):self.store.request_registration(self.email,fails)
        with self.assertRaises(AuthError):self.register(self.codes[-1][1])
        uid=verified_register(self.store,"Действующий","existing@example.com",self.password,self.password)
        code=self.issue("other@example.com")
        with self.assertRaises(AuthError):self.store.reset_password("existing@example.com",code,"NewPassword","NewPassword")
        r=[];self.store.request_reset("existing@example.com",lambda _,c:r.append(c))
        with self.assertRaises(AuthError):self.register(r[0],"different@example.com")
        self.assertEqual(self.store.user(self.store.login("existing@example.com",self.password))["id"],uid)
    def test_gui_registration_email_mock(self):
        cfg=MailConfig("smtp.example.com",465,"SSL","sender@example.com","test-only","sender@example.com")
        c=AppController(self.store,mail_config=cfg);c.start();a=c.auth
        try:
            a.view("register");a.reg_email.setText(self.email);a.reg_name.setText("Новый")
            a.reg_pass.setText(self.password);a.reg_confirm.setText(self.password)
            with patch("auth_ui.send_registration",side_effect=lambda cfg,e,code:self.codes.append((e,code))):
                a.request_registration()
                for _ in range(200):
                    if a._mail_job is None:break
                    QTest.qWait(20)
            self.assertEqual(self.codes[0][0],self.email);self.assertIn("Письмо отправлено",a.reg_msg.text())
            a.reg_code.setText(self.codes[0][1])
            with patch.object(QMessageBox,"information"):a.register()
            self.assertEqual(a.stack.currentWidget(),a.login_page)
            self.store.login(self.email,self.password)
        finally:a.close();self.app.processEvents()
    def test_email_message(self):
        cfg=MailConfig("smtp.example.com",465,"SSL","sender@example.com","test-only","sender@example.com")
        with patch("mail_service.smtplib.SMTP_SSL") as ssl:
            smtp=ssl.return_value.__enter__.return_value;smtp.send_message.return_value={}
            send_registration(cfg,self.email,"12345678")
            msg=smtp.send_message.call_args.args[0]
            self.assertEqual(msg["To"],self.email);self.assertIn("регистрации",msg["Subject"])
            self.assertIn("12345678",msg.get_body().get_content())

if __name__=="__main__":unittest.main()
