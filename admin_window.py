"""Изолированная панель администратора: учётные записи, аудит, почтовый сервис."""
from PySide6.QtWidgets import (QMainWindow,QWidget,QVBoxLayout,QLineEdit,QTableWidget,QTableWidgetItem,QAbstractItemView,
    QHeaderView,QDialog,QSpinBox,QMessageBox)
from PySide6.QtCore import Qt
from ui import label,button,panel,row,combo
from visuals import theme_style
from auth_ui import password_field,run_job
from mail_service import MailConfig,send_mail

def table(headers):
    t=QTableWidget(0,len(headers));t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().hide();t.setAlternatingRowColors(True)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return t

def fill(t,rows):
    t.setRowCount(0);t.setRowCount(len(rows))
    for i,values in enumerate(rows):
        for j,value in enumerate(values):
            text=str(value or "—");it=QTableWidgetItem(text);it.setToolTip(text);t.setItem(i,j,it)

class RecoveryMailDialog(QDialog):
    def __init__(self,admin):
        super().__init__(admin);self.admin=admin;self.controller=admin.controller
        self.controller.store.require_admin(admin.session)
        self._mail_job=None;self.setWindowTitle("Почта восстановления");self.resize(560,600)
        l=QVBoxLayout(self);l.setContentsMargins(24,20,24,20)
        l.addWidget(label("Настроить почтовый сервис","section"))
        l.addWidget(label("Укажите отдельный почтовый ящик проекта. Сначала будет отправлено тестовое письмо на адрес отправителя; затем настройки сохранятся в защищённом хранилище Windows.","muted",True))
        cfg=self.controller.recovery_mail_config
        self.host=QLineEdit(cfg.host if cfg else "smtp.mail.ru")
        self.port=QSpinBox();self.port.setRange(1,65535);self.port.setValue(cfg.port if cfg else 465)
        self.security=combo(["SSL","STARTTLS"],cfg.security if cfg else "SSL")
        self.security.currentTextChanged.connect(lambda x:self.port.setValue(465 if x=="SSL" else 587))
        self.user=QLineEdit(cfg.username if cfg else "");self.sender=QLineEdit(cfg.sender if cfg else "")
        self.user.setPlaceholderText("Почта отправителя");self.sender.setPlaceholderText("Можно оставить пустым, как логин")
        self.password=password_field("Пароль внешнего приложения, не пароль почты")
        for title,field in [("SMTP-сервер",self.host),("Порт",self.port),("Защита",self.security),("SMTP-логин",self.user),("Адрес отправителя",self.sender),("Пароль приложения",self.password)]:
            l.addWidget(label(title));l.addWidget(field)
        self.msg=label("","muted",True);l.addWidget(self.msg)
        self.test=button("Отправить тестовое письмо и сохранить",self.save,"primary");l.addWidget(self.test)
        self.close_button=button("Закрыть",self.reject);l.addWidget(self.close_button)
    def busy(self):return bool(self._mail_job and self._mail_job.isRunning())
    def reject(self):
        if not self.busy():super().reject()
    def closeEvent(self,e):
        if self.busy():e.ignore()
        else:super().closeEvent(e)
    def save(self):
        if self.busy():return
        try:
            self.controller.store.require_admin(self.admin.session)
            host=self.host.text().strip();user=self.user.text().strip();port=self.port.value();security=self.security.currentText()
            password=self.password.text();old=self.controller.recovery_mail_config
            if not password and old and (host,user,port,security)==(old.host,old.username,old.port,old.security):password=old.password
            cfg=MailConfig(host,port,security,user,password,self.sender.text().strip() or user).validate()
        except Exception as e:self.msg.setText(str(e));return
        self.test.setEnabled(False);self.close_button.setEnabled(False);self.msg.setText("Отправляем тестовое письмо…")
        def done(ok,error):
            self.test.setEnabled(True);self.close_button.setEnabled(True)
            if not ok:self.msg.setText(error);return
            try:
                persisted=self.controller.configure_recovery(self.admin.session,cfg)
                self.password.clear()
                self.msg.setText("Сервер принял тестовое письмо. "+("Настройки сохранены. Восстановление работает после перезапуска." if persisted else "SMTP настроен до закрытия. Не удалось сохранить в хранилище Windows."))
                self.admin.refresh_status()
            except Exception as e:self.msg.setText(str(e))
        run_job(self,lambda:send_mail(cfg,cfg.sender,"Щепотка — проверка почты","Почтовый сервер настроен для отправки кодов восстановления и отчётов."),done)

class AdminWindow(QMainWindow):
    def __init__(self,controller,session):
        super().__init__();self.controller=controller;self.store=controller.store;self.session=session;self.user=self.store.require_admin(session)
        self.setWindowTitle("Щепотка — панель администратора");self.resize(1240,820);self.setMinimumSize(850,600);self.setStyleSheet(theme_style(False))
        central=QWidget();central.setObjectName("page");self.setCentralWidget(central);root=QVBoxLayout(central);root.setContentsMargins(25,20,25,20);root.setSpacing(13)
        top=row();top.addWidget(label("Панель администратора","heading"),1);top.addWidget(label(self.user["name"],"muted"));top.addWidget(button("Выйти",self.logout));root.addLayout(top)
        root.addWidget(label("Учётные записи и журнал действий. Личные рецепты, содержимое поисковых запросов, пароли и коды скрыты.","muted",True))
        box,l=panel("Почтовый сервис");root.addWidget(box);r=row();self.mail_status=label("","muted",True);r.addWidget(self.mail_status,1)
        r.addWidget(button("Настроить почту",self.configure,"primary"));l.addLayout(r)
        box,l=panel("Пользователи");root.addWidget(box,2)
        rr=row();self.search=QLineEdit();self.search.setPlaceholderText("Поиск по имени или email");rr.addWidget(self.search,1);self.count=label("","muted");rr.addWidget(self.count);rr.addWidget(button("Обновить",self.refresh));l.addLayout(rr)
        self.users=table(["Имя","Электронная почта","Роль","Регистрация (UTC)","Последний вход (UTC)"]);l.addWidget(self.users,1)
        box,l=panel("История выбранного аккаунта");root.addWidget(box,2);r=row();self.selected=label("Выберите пользователя","muted",True);r.addWidget(self.selected,1)
        self.event_filter=QLineEdit();self.event_filter.setPlaceholderText("Фильтр по действию");r.addWidget(self.event_filter,1);l.addLayout(r)
        self.history=table(["Дата / время (UTC)","Действие","Раздел"]);l.addWidget(self.history,1);self.events=label("","muted");l.addWidget(self.events)
        self._users=[];self._history=[];self.search.textChanged.connect(self.refresh);self.users.itemSelectionChanged.connect(self.select_user);self.event_filter.textChanged.connect(self.display_history)
        self.refresh_status();self.refresh()
    def refresh_status(self):
        self.store.require_admin(self.session)
        cfg=self.controller.recovery_mail_config
        self.mail_status.setText("Почта подключена · "+cfg.sender if cfg else "Почта не подключена — восстановление недоступно.")
    def refresh(self,*_):
        self.store.require_admin(self.session)
        previous=self.users.currentRow();uid=self._users[previous]["id"] if 0<=previous<len(self._users) else None
        self._users=self.store.admin_users(self.session,self.search.text())
        self.users.blockSignals(True)
        fill(self.users,[[x["name"],x["email"],"Администратор" if x["role"]=="admin" else "Пользователь",x["created_at"],x["last_login"]] for x in self._users])
        self.users.blockSignals(False);self.count.setText(f"Аккаунтов: {len(self._users)}")
        idx=next((i for i,x in enumerate(self._users) if x["id"]==uid),0)
        if self._users:self.users.selectRow(idx);self.select_user()
        else:self.select_user()
    def select_user(self):
        self.store.require_admin(self.session)
        i=self.users.currentRow()
        if not 0<=i<len(self._users):
            self.selected.setText("Выберите пользователя");self._history=[];self.display_history();return
        u=self._users[i];self.selected.setText(u["name"]+" · "+u["email"])
        try:self._history=self.store.admin_history(self.session,u["id"])
        except Exception as e:self._history=[];self.selected.setText(str(e))
        self.display_history()
    def display_history(self,*_):
        self.store.require_admin(self.session)
        q=self.event_filter.text().strip().casefold()
        rows=[x for x in self._history if not q or q in (x["event"]+" "+x["source"]).casefold()]
        fill(self.history,[[x["created_at"],x["event"],x["source"]] for x in rows]);self.events.setText(f"Записей: {len(rows)} (до 1000 последних)")
    def configure(self):
        self.store.require_admin(self.session);RecoveryMailDialog(self).exec();self.refresh_status()
    def busy(self):return False
    def logout(self):self.controller.logout()
    def closeEvent(self,event):
        if self.controller.main is self:self.controller.finish()
        super().closeEvent(event)
