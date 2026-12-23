"""Личный профиль, история операций и отчёты."""
from pathlib import Path
from datetime import date
from PySide6.QtCore import Qt,QDate
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QDialog,QLineEdit,QTextEdit,QFileDialog,QMessageBox,
    QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,QComboBox,QTextBrowser,QCheckBox)
from ui import label,button,panel,row,combo,textedit
from extra_pages import page_shell,date_edit,selected_date
from auth_ui import password_field,SmtpDialog,run_job
from accounts import normalize_email
from mail_service import send_mail
import database as db
from reporting import report_book,report_analysis,report_html,report_bytes,FORMATS

class ProfileEdit(QDialog):
    def __init__(self,main):
        super().__init__(main);self.main=main;self.user=main.store.user(main.session);self.setWindowTitle("Редактирование профиля");self.resize(520,390)
        l=QVBoxLayout(self);l.setContentsMargins(22,20,22,20);l.addWidget(label("Личные данные","section"))
        self.name=QLineEdit(self.user["name"]);self.name.setMaxLength(80)
        self.email=QLineEdit(self.user["email"]);self.bio=textedit(self.user["bio"],"О себе, любимые блюда",95)
        self.password=password_field("Нужен только при изменении почты")
        for t,f in [("Имя",self.name),("Электронная почта",self.email),("О себе",self.bio),("Текущий пароль",self.password)]:l.addWidget(label(t));l.addWidget(f)
        rr=row();rr.addWidget(button("Отмена",self.reject));rr.addWidget(button("Сохранить",self.save,"primary"));l.addLayout(rr)
    def save(self):
        try:
            self.main.store.update_profile(self.main.session,self.name.text(),self.email.text(),self.bio.toPlainText(),self.password.text());db.log_operation("Профиль","Личные данные обновлены");self.accept()
        except Exception as e:QMessageBox.warning(self,"Проверьте данные",str(e))

class PasswordDialog(QDialog):
    def __init__(self,main):
        super().__init__(main);self.main=main;self.setWindowTitle("Смена пароля");self.resize(460,300)
        l=QVBoxLayout(self);l.setContentsMargins(22,20,22,20);l.addWidget(label("Изменить пароль","section"))
        self.old=password_field("Текущий пароль");self.new=password_field("Не менее 8 символов");self.confirm=password_field("Повторите новый пароль")
        for t,f in [("Старый пароль",self.old),("Новый пароль",self.new),("Подтверждение",self.confirm)]:l.addWidget(label(t));l.addWidget(f)
        l.addWidget(button("Изменить пароль",self.save,"primary"))
    def save(self):
        try:
            self.main.store.change_password(self.main.session,self.old.text(),self.new.text(),self.confirm.text());db.log_operation("Безопасность","Пароль изменён");self.accept()
        except Exception as e:QMessageBox.warning(self,"Пароль",str(e))

class ProfilePage(QWidget):
    def __init__(self,main):
        super().__init__();self.main=main;u=main.store.user(main.session)
        body=page_shell(self,"Личный профиль","Управляйте аккаунтом и настройками доступа к вашей книге.")
        box,l=panel("Мой аккаунт");body.addWidget(box)
        rr=row();avatar=label(u["name"][:1].upper(),"avatar");avatar.setFixedSize(72,72);avatar.setAlignment(Qt.AlignmentFlag.AlignCenter);rr.addWidget(avatar)
        info=QVBoxLayout();info.addWidget(label(u["name"],"section",True));info.addWidget(label(u["email"],"muted",True));rr.addLayout(info,1);rr.addWidget(button("Редактировать профиль",self.edit,"primary"));l.addLayout(rr)
        l.addWidget(label("О себе","muted"));l.addWidget(label(u["bio"] or "Описание пока не добавлено","",True))
        l.addWidget(label("Дата регистрации: "+u["created_at"][:10],"muted"))
        box,l=panel("Безопасность");body.addWidget(box);l.addWidget(label("Пароль хранится в виде хэша с индивидуальной солью. Для смены пароля требуется текущий пароль.","muted",True));l.addWidget(button("Изменить пароль",self.change))
        l.addWidget(button("Настройка SMTP-почты",self.mail))
        l.addWidget(button("Выйти из аккаунта",main.logout,"danger"))
        body.addStretch()
    def edit(self):
        if ProfileEdit(self.main).exec():self.main.navigate("Профиль")
    def change(self):
        if PasswordDialog(self.main).exec():QMessageBox.information(self,"Готово","Пароль изменён.")
    def mail(self):
        if SmtpDialog(self.main.controller,self).exec():QMessageBox.information(self,"Готово","Настройки почты приняты на этот запуск.")

class OperationsPage(QWidget):
    def __init__(self,main):
        super().__init__();self.main=main;self.ops=[]
        body=page_shell(self,"История операций","Поиск по действиям, просмотрам, запросам ИИ и сохранённым результатам.")
        r=row();self.search=QLineEdit();self.search.setPlaceholderText("Найти действие или запрос");r.addWidget(self.search,3)
        self.action=combo(["Все действия"]+db.operation_types());r.addWidget(self.action,2);body.addLayout(r)
        rr=row();self.filter_dates=QCheckBox("Фильтр по датам")
        self.start=date_edit(date.today().replace(day=1));self.end=date_edit(date.today());rr.addWidget(self.filter_dates);rr.addWidget(self.start);rr.addWidget(self.end);rr.addStretch();body.addLayout(rr)
        self.start.setEnabled(False);self.end.setEnabled(False)
        self.count=label("","section");body.addWidget(self.count)
        self.table=QTableWidget(0,4);self.table.setHorizontalHeaderLabels(["Дата","Операция","Подробности","Результат"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents);self.table.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch);self.table.setMinimumHeight(320);body.addWidget(self.table,1)
        self.open_result=button("Просмотреть сохранённый результат",self.open_analysis,"primary");self.open_result.setEnabled(False);body.addWidget(self.open_result)
        self.table.itemSelectionChanged.connect(self.selection);self.table.cellDoubleClicked.connect(lambda r,c:self.open_analysis())
        self.search.textChanged.connect(self.reload);self.action.currentTextChanged.connect(self.reload);self.start.dateChanged.connect(self.reload);self.end.dateChanged.connect(self.reload);self.filter_dates.toggled.connect(self.dates)
        self.reload()
    def dates(self,checked):
        self.start.setEnabled(checked);self.end.setEnabled(checked);self.reload()
    def reload(self,*_):
        start=selected_date(self.start) if self.filter_dates.isChecked() else None
        end=selected_date(self.end) if self.filter_dates.isChecked() else None
        if start and start>end:self.ops=[]
        else:self.ops=db.list_operations(self.search.text(),self.action.currentText(),start,end)
        self.count.setText(f"Операций: {len(self.ops)}");self.table.setRowCount(0);self.table.setRowCount(len(self.ops))
        for i,x in enumerate(self.ops):
            for j,v in enumerate([x["created_at"],x["action"],x["detail"],f"Отчёт №{x['analysis_id']}" if x["analysis_id"] else "—"]):
                item=QTableWidgetItem(str(v));item.setToolTip(str(v));self.table.setItem(i,j,item)
        self.selection()
    def selection(self):
        i=self.table.currentRow();self.open_result.setEnabled(0<=i<len(self.ops) and bool(self.ops[i]["analysis_id"]))
    def open_analysis(self):
        i=self.table.currentRow()
        if 0<=i<len(self.ops) and self.ops[i]["analysis_id"]:self.main.open_reports(self.ops[i]["analysis_id"])

class ReportsPage(QWidget):
    def __init__(self,main,analysis_id=None):
        super().__init__();self.main=main;self._mail_job=None;self.report=None
        body=page_shell(self,"Отчёты и экспорт","Просмотрите статистику книги или сохранённый результат ИИ-подбора.")
        box,l=panel("Выбор отчёта");body.addWidget(box)
        self.select=QComboBox();self.select.addItem("Статистика книги рецептов",None)
        for a in db.list_analyses():
            self.select.addItem(f"ИИ №{a['id']} · {a['best_title']} · {a['created_at'][:10]}",a["id"])
        if analysis_id is not None:self.select.setCurrentIndex(max(0,self.select.findData(analysis_id)))
        l.addWidget(self.select)
        self.preview=QTextBrowser();self.preview.setReadOnly(True);self.preview.setStyleSheet("background: #fffdf8; color: #403d32;");self.preview.setMinimumHeight(300);self.preview.setOpenExternalLinks(False);body.addWidget(self.preview)
        export=row();self.format=combo(list(FORMATS),"PDF");export.addWidget(label("Формат"));export.addWidget(self.format);export.addStretch();self.save_btn=button("Сохранить отчёт",self.save,"primary");export.addWidget(self.save_btn);body.addLayout(export)
        box,l=panel("Отправка по электронной почте");body.addWidget(box);l.addWidget(label("Адрес получателя"))
        rr=row();self.email=QLineEdit(main.store.user(main.session)["email"]);self.email.setPlaceholderText("name@example.com");rr.addWidget(self.email,1);self.send_btn=button("Отправить отчёт",self.send,"primary");rr.addWidget(self.send_btn);l.addLayout(rr)
        self.state=label("","muted",True);l.addWidget(self.state);l.addWidget(button("Настроить почтовый сервис",self.setup,"flat"));body.addStretch()
        self.select.currentIndexChanged.connect(self.render);self.render()
    def render(self,*_):
        u=self.main.store.user(self.main.session);aid=self.select.currentData()
        self.report=report_book(u) if aid is None else report_analysis(u,aid)
        self.preview.setHtml(report_html(self.report))
    def setup(self):
        if self._mail_job and self._mail_job.isRunning():return
        if SmtpDialog(self.main.controller,self).exec():self.state.setText("Настройки приняты. Проверка соединения будет выполнена при отправке.")
    def save(self):
        fmt=self.format.currentText();suffix,_=FORMATS[fmt]
        filename,_=QFileDialog.getSaveFileName(self,"Сохранить отчёт","shchepotka_report"+suffix,f"{fmt} (*{suffix})")
        if not filename:return
        if not filename.lower().endswith(suffix):filename+=suffix
        try:
            Path(filename).write_bytes(report_bytes(self.report,fmt));db.log_operation("Экспорт отчёта",self.report["title"]+" · "+fmt,self.select.currentData())
            self.main.statusBar().showMessage("Отчёт сохранён",4000)
        except Exception as e:QMessageBox.warning(self,"Ошибка экспорта",str(e))
    def send(self):
        try:
            email=normalize_email(self.email.text());config=self.main.controller.mail_config
            if not config:raise ValueError("Сначала настройте почтовый сервис.")
            config.validate();fmt=self.format.currentText();suffix,mime=FORMATS[fmt];data=report_bytes(self.report,fmt)
        except Exception as e:self.state.setText(str(e));return
        if QMessageBox.question(self,"Подтвердите отправку",f"Отправить сформированный отчёт с данными вашей книги на {email}?")!=QMessageBox.StandardButton.Yes:return
        title=self.report["title"];aid=self.select.currentData()
        self.send_btn.setEnabled(False);self.state.setText("Отправка…")
        def done(ok,error):
            self.send_btn.setEnabled(True)
            if ok:
                db.log_operation("Отправка отчёта",title+" · "+fmt,aid);self.state.setText("Письмо принято почтовым сервером.");QMessageBox.information(self,"Отправка","Почтовый сервер принял письмо.")
            else:self.state.setText(error)
        run_job(self,lambda:send_mail(config,email,title,"Здравствуйте! Во вложении отчёт из приложения «Щепотка».",data,"shchepotka_report"+suffix,mime),done)
