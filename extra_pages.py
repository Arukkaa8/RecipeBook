"""Календарь, список покупок, история, статистика и настройки."""
import time
from datetime import date,timedelta
from pathlib import Path
from collections import Counter
from PySide6.QtCore import Qt,QDate,QObject,Signal,QTimer
from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QDialog,QDateEdit,
    QSpinBox,QComboBox,QLineEdit,QCheckBox,QFileDialog,QMessageBox,QProgressBar,QFrame,QInputDialog)
from database import get_all_recipes,get_recipe
from extras import *
from ui import label,button,panel,row,combo,scrollable,FoodPhoto

DAYS=("Понедельник","Вторник","Среда","Четверг","Пятница","Суббота","Воскресенье")

def page_shell(page,title,subtitle):
    page.setObjectName("page"); root=QVBoxLayout(page); root.setContentsMargins(0,0,0,0)
    a,body=scrollable();root.addWidget(a);body.addWidget(label(title,"heading",True))
    body.addWidget(label(subtitle,"muted",True));return body

def selected_date(widget):
    return date.fromisoformat(widget.date().toString("yyyy-MM-dd"))

def date_edit(value=None):
    w=QDateEdit(); w.setCalendarPopup(True);w.setDisplayFormat("dd.MM.yyyy")
    value=value or date.today(); w.setDate(QDate(value.year,value.month,value.day));return w

class PlanDialog(QDialog):
    def __init__(self,main,day=None,recipe=None,meal=None):
        super().__init__(main);self.setWindowTitle("Добавить в календарь");self.resize(470,300)
        l=QVBoxLayout(self);l.setContentsMargins(24,20,24,20);l.addWidget(label("Запланировать блюдо","section"))
        self.d=date_edit(day);l.addWidget(label("Дата"));l.addWidget(self.d)
        self.meal=combo(MEALS,meal or "Ужин");l.addWidget(label("Приём пищи"));l.addWidget(self.meal)
        self.recipes=[r for r in get_all_recipes() if not r["is_draft"]]
        self.recipe=QComboBox()
        for r in self.recipes:self.recipe.addItem(r["title"],r["id"])
        if recipe:
            self.recipe.setCurrentIndex(max(0,self.recipe.findData(recipe["id"])))
        l.addWidget(label("Рецепт"));l.addWidget(self.recipe)
        self.portions=QSpinBox();self.portions.setRange(1,100);self.portions.setValue(recipe["servings"] if recipe else 2)
        l.addWidget(label("Порции"));l.addWidget(self.portions)
        self.recipe.currentIndexChanged.connect(lambda idx:self.portions.setValue(self.recipes[idx]["servings"]) if idx>=0 else None)
        r=row();r.addStretch();r.addWidget(button("Отмена",self.reject));b=button("Сохранить",self.save,"primary");b.setEnabled(bool(self.recipes));r.addWidget(b);l.addLayout(r)
    def save(self):
        try: plan_add(selected_date(self.d),self.meal.currentText(),self.recipe.currentData(),self.portions.value());self.accept()
        except Exception as e:QMessageBox.warning(self,"Календарь",str(e))

class PlannerPage(QWidget):
    def __init__(self,main):
        super().__init__();self.main=main
        today=date.today();self.start=today-timedelta(days=today.weekday())
        self.body=page_shell(self,"Календарь приготовления","Планируйте любимые блюда на неделю и собирайте продукты заранее.")
        controls=row();controls.addWidget(button("←",lambda:self.shift(-7)))
        self.period=label("","section");controls.addWidget(self.period,1);controls.addWidget(button("→",lambda:self.shift(7)))
        controls.addWidget(button("Сегодня",self.today));controls.addWidget(button("+ Блюдо",lambda:self.add(),"primary"));self.body.addLayout(controls)
        self.days_layout=QGridLayout();self.days_layout.setSpacing(12);self.body.addLayout(self.days_layout)
        box,l=panel("Список покупок на неделю");self.body.addWidget(box)
        self.available=QLineEdit();self.available.setPlaceholderText("Уже есть дома (необязательно): томаты, мука…");l.addWidget(self.available)
        l.addWidget(label("В список попадут отсутствующие названия продуктов без дубликатов. Количество проверьте по рецептам.","muted",True))
        rr=row();rr.addWidget(button("Собрать список покупок",self.generate,"primary"));rr.addWidget(button("Открыть список",lambda:main.navigate("Покупки")));l.addLayout(rr);self.body.addStretch()
        self.render()
    def shift(self,n):self.start+=timedelta(days=n);self.render()
    def today(self):
        t=date.today();self.start=t-timedelta(days=t.weekday());self.render()
    def add(self,day=None,meal=None):
        if PlanDialog(self.main,day=day or (date.today() if self.start<=date.today()<=self.start+timedelta(days=6) else self.start),meal=meal).exec():self.render()
    def delete(self,pid):
        plan_remove(pid);self.render()
    def generate(self):
        count=shopping_from_plan(self.start,self.start+timedelta(days=6),self.available.text())
        self.main.statusBar().showMessage(f"Добавлено продуктов: {count}",5000);self.main.navigate("Покупки")
    def render(self):
        while self.days_layout.count():
            x=self.days_layout.takeAt(0); w=x.widget()
            if w:w.hide();w.setParent(None);w.deleteLater()
        end=self.start+timedelta(days=6);self.period.setText(f"{self.start:%d.%m} — {end:%d.%m.%Y}")
        items=plan_range(self.start,end)
        for i,dayname in enumerate(DAYS):
            dt=self.start+timedelta(days=i);box,l=panel()
            r=row();r.addWidget(label(dayname,"section"),1);r.addWidget(label(dt.strftime("%d.%m"),"muted"));l.addLayout(r)
            if dt==date.today():l.addWidget(label("Сегодня","good"))
            dayitems=[r for r in items if r["day"]==str(dt)]
            if not dayitems:l.addWidget(label("Нет запланированных блюд","muted",True))
            for item in dayitems:
                rr=row();rr.addWidget(button(f"{item['meal']} · {item['title']}\n{item['portions']} порц.",lambda r=item:self.main.open_recipe_details(r),"flat"),1)
                rr.addWidget(button("×",lambda p=item['plan_id']:self.delete(p),"flat"));l.addLayout(rr)
            l.addWidget(button("+ Добавить блюдо",lambda d=dt:self.add(d),"flat"));l.addStretch(1)
            self.days_layout.addWidget(box,i//2,i%2)
        for j in range(2):self.days_layout.setColumnStretch(j,1)

class ShoppingPage(QWidget):
    def __init__(self,main):
        super().__init__();self.main=main
        body=page_shell(self,"Список покупок","Добавляйте нужные продукты вручную, из ИИ-подбора или календаря.")
        box,l=panel("Добавить продукты");body.addWidget(box);r=row()
        self.input=QLineEdit();self.input.setPlaceholderText("Например: лук, молоко, яйца");r.addWidget(self.input,1);r.addWidget(button("+ Добавить",self.add,"primary"));l.addLayout(r);self.input.returnPressed.connect(self.add)
        top=row();self.summary=label("","section");top.addWidget(self.summary,1);top.addWidget(button("Удалить купленное",self.clear));body.addLayout(top)
        self.progress=QProgressBar();self.progress.setRange(0,100);body.addWidget(self.progress)
        box,l=panel();body.addWidget(box);self.list_l=l;body.addStretch()
        self.render()
    def add(self):
        import re
        if self.input.text().strip():
            shopping_add(re.split(r"[,;\n]+",self.input.text()));self.input.clear();self.render()
    def clear(self):
        shopping_clear_done();self.render()
    def remove(self,i):
        shopping_remove(i);self.render()
    def check(self,i,checked):
        shopping_check(i,checked);self.update_progress()
    def update_progress(self):
        items=shopping_list();k=sum(x["checked"] for x in items)
        self.summary.setText(f"Куплено {k} из {len(items)}");self.progress.setValue(round(100*k/len(items)) if items else 0)
    def render(self):
        while self.list_l.count():
            item=self.list_l.takeAt(0);w=item.widget()
            if w:w.hide();w.setParent(None);w.deleteLater()
        items=shopping_list()
        if not items:self.list_l.addWidget(label("Список пока пуст.","muted"))
        for x in items:
            w=QWidget();r=QHBoxLayout(w);r.setContentsMargins(4,3,4,3);cb=QCheckBox(x["name"]);cb.setChecked(bool(x["checked"]));cb.toggled.connect(lambda state,i=x["id"]:self.check(i,state));r.addWidget(cb,1)
            r.addWidget(label(x["source"],"muted"));r.addWidget(button("×",lambda i=x["id"]:self.remove(i),"flat"));self.list_l.addWidget(w)
        self.update_progress()

class HistoryPage(QWidget):
    def __init__(self,main):
        super().__init__();self.main=main;body=page_shell(self,"История просмотров","Вернитесь к рецептам, которые недавно открывали.")
        body.addWidget(button("Очистить историю",self.clear))
        data=history()
        if not data:body.addWidget(label("Пока нет просмотренных рецептов.","muted",True))
        for r in data:
            box,l=panel();body.addWidget(box);h=row();ph=FoodPhoto(r,76);ph.setFixedWidth(114);h.addWidget(ph)
            inf=QVBoxLayout();inf.addWidget(label(r['title'],"cardTitle",True));inf.addWidget(label(f"Просмотров: {r['views']} · {r['last_viewed'][:10]}","muted"));h.addLayout(inf,1);h.addWidget(button("Открыть",lambda r=r:main.open_recipe_details(r)));l.addLayout(h)
        body.addStretch()
    def clear(self):
        if QMessageBox.question(self,"История","Очистить историю просмотров?")==QMessageBox.StandardButton.Yes:
            clear_history();self.main.navigate("История")

class StatsPage(QWidget):
    def __init__(self,main):
        super().__init__();body=page_shell(self,"Моя статистика","Как устроена ваша коллекция рецептов.")
        rs=[x for x in get_all_recipes() if not x["is_draft"]];h=history();rated=[x['rating'] for x in rs if x['rating']]
        top=row();body.addLayout(top)
        for title,value,tip in [("Рецепты",len(rs),"В личной книге"),("Избранное",sum(r["is_favorite"] for r in rs),"Любимые блюда"),("Оценка",f"{sum(rated)/len(rated):.1f} / 5" if rated else "—","Средняя по оценённым"),("Просмотры",sum(x["views"] for x in h),"Открытия карточек")]:
            box,l=panel();top.addWidget(box,1);l.addWidget(label(title,"muted"));l.addWidget(label(value,"statValue"));l.addWidget(label(tip,"tiny",True))
        cols=row();body.addLayout(cols)
        box,l=panel("Рецепты по категориям");cols.addWidget(box,1)
        counts=Counter(r["category"] for r in rs)
        if not counts:l.addWidget(label("Пока нет данных","muted"))
        for name,n in counts.most_common():
            rr=row();rr.addWidget(label(name),1);rr.addWidget(label(f"{n}","good"));l.addLayout(rr)
            pb=QProgressBar();pb.setRange(0,max(1,len(rs)));pb.setValue(n);pb.setTextVisible(False);l.addWidget(pb)
        box,l=panel("Самые просматриваемые");cols.addWidget(box,1)
        if not h:l.addWidget(label("Откройте рецепты, чтобы появилась статистика.","muted",True))
        for r in sorted(h,key=lambda x:-x["views"])[:5]:
            rr=row();rr.addWidget(button(r["title"],lambda r=r:main.open_recipe_details(r),"flat"),1);rr.addWidget(label(str(r["views"]),"good"));l.addLayout(rr)
        box,l=panel("Высокие оценки");body.addWidget(box)
        best=sorted((r for r in rs if r["rating"]),key=lambda r:-r["rating"])[:5]
        if not best:l.addWidget(label("Поставьте оценку на карточке рецепта.","muted",True))
        for r in best:l.addWidget(button(r["title"]+"  ·  "+"★"*r["rating"],lambda r=r:main.open_recipe_details(r),"flat"))
        body.addStretch()

class CookTimer(QObject):
    changed=Signal(int,bool)
    finished=Signal()
    def __init__(self,parent=None):
        super().__init__(parent);self.seconds=0;self.running=False;self.deadline=0.;self.timer=QTimer(self);self.timer.setInterval(200);self.timer.timeout.connect(self.tick)
    def set_seconds(self,seconds):
        self.timer.stop();self.running=False;self.seconds=max(0,int(seconds));self.changed.emit(self.seconds,False)
    def start(self):
        if self.seconds<=0 or self.running:return
        self.running=True;self.deadline=time.monotonic()+self.seconds;self.timer.start();self.changed.emit(self.seconds,True)
    def tick(self):
        import math
        s=max(0,math.ceil(self.deadline-time.monotonic()))
        if s!=self.seconds:self.seconds=s;self.changed.emit(s,self.running)
        if not s:
            self.running=False;self.timer.stop();self.changed.emit(0,False);self.finished.emit()
    def pause(self):
        if not self.running:return
        self.tick();self.timer.stop();self.running=False;self.changed.emit(self.seconds,False)

class TimerPage(QWidget):
    def __init__(self,main):
        super().__init__();self.main=main;self.t=main.cook_timer
        body=page_shell(self,"Кухонный таймер","Таймер продолжает работать при переходе между разделами.")
        box,l=panel("Обратный отсчёт");body.addWidget(box)
        self.display=label("","timerValue");self.display.setAlignment(Qt.AlignmentFlag.AlignCenter);l.addWidget(self.display)
        r=row();r.addWidget(label("Минуты"));self.minutes=QSpinBox();self.minutes.setRange(0,1440);self.minutes.setValue(self.t.seconds//60 if self.t.seconds else 10);r.addWidget(self.minutes)
        r.addWidget(label("Секунды"));self.seconds=QSpinBox();self.seconds.setRange(0,59);self.seconds.setValue(self.t.seconds%60);r.addWidget(self.seconds);r.addWidget(button("Установить",self.apply));l.addLayout(r)
        rr=row()
        self.start=button("Старт",self.start_timer,"primary");rr.addWidget(self.start);rr.addWidget(button("Пауза",self.t.pause));rr.addWidget(button("Сброс",lambda:self.t.set_seconds(0)));l.addLayout(rr);body.addStretch()
        self.t.changed.connect(self.update);self.update(self.t.seconds,self.t.running)
    def apply(self):self.t.set_seconds(self.minutes.value()*60+self.seconds.value())
    def start_timer(self):
        if not self.t.seconds:self.apply()
        self.t.start()
    def update(self,n,active):
        m,s=divmod(n,60);h,m=divmod(m,60);self.display.setText(f"{h:02}:{m:02}:{s:02}" if h else f"{m:02}:{s:02}");self.start.setEnabled(not active)

class SettingsPage(QWidget):
    def __init__(self,main):
        super().__init__();self.main=main;body=page_shell(self,"Настройки","Оформление и сохранность вашей личной книги.")
        box,l=panel("Внешний вид");body.addWidget(box);self.theme=combo(["Светлая","Тёмная"],"Тёмная" if main.dark else "Светлая");l.addWidget(self.theme);self.theme.currentTextChanged.connect(lambda s:main.change_theme(s=="Тёмная"))
        box,l=panel("Резервная копия базы");body.addWidget(box)
        l.addWidget(label("Сохраните SQLite с рецептами, оценками, планами и покупками. Файлы загруженных фотографий находятся отдельно в assets/user — храните также копию этой папки.","muted",True))
        l.addWidget(button("Создать резервную копию",self.backup,"primary"));l.addWidget(button("Восстановить из копии",self.restore))
        box,l=panel("О фотографиях");body.addWidget(box)
        l.addWidget(label("Иллюстративные фотографии Wikimedia Commons, авторы и условия использования указаны в assets/Источники_фото.md.","muted",True));body.addStretch()
    def backup(self):
        path,_=QFileDialog.getSaveFileName(self,"Сохранить копию","recipes_backup.db","SQLite (*.db)")
        if path:
            try: backup_database(path);QMessageBox.information(self,"Резервная копия","Копия базы успешно создана.")
            except Exception as e:QMessageBox.warning(self,"Ошибка",str(e))
    def restore(self):
        path,_=QFileDialog.getOpenFileName(self,"Выберите копию","","SQLite (*.db *.sqlite *.sqlite3)")
        if path and QMessageBox.question(self,"Восстановление","Текущие данные будут заменены. Перед этим программа сохранит их резервную копию. Продолжить?")==QMessageBox.StandardButton.Yes:
            try:
                safety=restore_database(path);QMessageBox.information(self,"Готово",f"База восстановлена. Предыдущая копия: {safety.name}");self.main.dark=get_setting("theme","light")=="dark";self.main.apply_theme();self.main.navigate("Главная")
            except Exception as e:QMessageBox.warning(self,"Ошибка",str(e))
