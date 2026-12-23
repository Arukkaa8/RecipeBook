"""Щепотка — локальная книга рецептов на Python/PySide6."""
import sys
import sqlite3
from PySide6.QtCore import Qt,QPropertyAnimation,QEasingCurve,QSize,QTimer
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QFrame,
    QLabel,QLineEdit,QStackedWidget,QScrollArea,QMessageBox,QInputDialog,QMenu,QSizePolicy,QGraphicsDropShadowEffect)
from PySide6.QtGui import QColor
import database as db
from database import (initialize_database,get_all_recipes,get_collections,add_collection,CATEGORIES,DIFFICULTIES,
    delete_recipe,toggle_favorite,get_recipe)
from add_recipe_dialog import RecipeForm
from recipe_details_dialog import RecipeDetailsDialog
from ai_page import AIPage
from ui import STYLE,label,button,panel,row,combo,scrollable,FoodPhoto
from visuals import theme_style,glyph
from extras import get_setting,set_setting,track_view
from extra_pages import PlannerPage,ShoppingPage,HistoryPage,StatsPage,TimerPage,SettingsPage,CookTimer
from account_pages import ProfilePage,OperationsPage,ReportsPage

EXTRA_PAGES={"Календарь":PlannerPage,"Покупки":ShoppingPage,"История":HistoryPage,
             "Статистика":StatsPage,"Таймер":TimerPage,"Настройки":SettingsPage,
             "Профиль":ProfilePage,"История операций":OperationsPage,"Отчёты":ReportsPage}


class RecipeCard(QFrame):
    def __init__(self,recipe,main,compact=False):
        super().__init__(); self.setObjectName("recipeCard"); self.setMinimumWidth(180)
        self.recipe=recipe; self.main=main
        self.shadow=QGraphicsDropShadowEffect(self); self.shadow.setBlurRadius(1); self.shadow.setOffset(0,2); self.shadow.setColor(QColor(50,65,45,65)); self.setGraphicsEffect(self.shadow)
        self.anim=QPropertyAnimation(self.shadow,b"blurRadius",self);self.anim.setDuration(180);self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        outer=QHBoxLayout(self) if compact else QVBoxLayout(self)
        outer.setContentsMargins(8,8,8,9); outer.setSpacing(7)
        photo=FoodPhoto(recipe,108 if compact else 151)
        photo.setCursor(Qt.CursorShape.PointingHandCursor)
        photo.mousePressEvent=lambda e:main.open_recipe_details(recipe)
        picture=QWidget(); overlay=QGridLayout(picture); overlay.setContentsMargins(0,0,0,0)
        overlay.addWidget(photo,0,0)
        badge=label(recipe.get("collection") or recipe["category"],"photoBadge")
        overlay.addWidget(badge,0,0,Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft)
        badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        heart=button("♥" if recipe["is_favorite"] else "♡",lambda:main.change_favorite(recipe["id"]),"heart"); heart.setToolTip("Избранное")
        heart.setFixedSize(32,32); heart.setCheckable(True); heart.setChecked(bool(recipe["is_favorite"]))
        overlay.addWidget(heart,0,0,Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignRight)
        if compact: picture.setFixedWidth(190)
        outer.addWidget(picture)
        content=QVBoxLayout(); content.setSpacing(4); outer.addLayout(content,1)
        title=label(recipe["title"],"cardTitle",True); title.setMinimumHeight(44); title.setMaximumHeight(48); title.setToolTip(recipe["title"]); title.setCursor(Qt.CursorShape.PointingHandCursor); title.mousePressEvent=lambda e:main.open_recipe_details(recipe); content.addWidget(title)
        content.addWidget(label(f"◷ {recipe['cooking_time']} мин  ·  {recipe['difficulty']}  ·  {recipe['servings']} порц.","muted",True))
        footer=row(); footer.addWidget(label(("★ "+str(recipe.get("rating"))+"/5") if recipe.get("rating") else "Без оценки","rating"),1)
        menu=button("•••",None,"flat"); popup=QMenu(menu); popup.addAction("Открыть",lambda:main.open_recipe_details(recipe)); popup.addAction("Редактировать",lambda:main.open_form(recipe)); popup.addAction("Удалить",lambda:main.remove_recipe(recipe["id"])); menu.setMenu(popup); footer.addWidget(menu); content.addLayout(footer)

    def animate_hover(self,active):
        self.setProperty("hover",active);self.style().unpolish(self);self.style().polish(self)
        self.anim.stop();self.anim.setStartValue(self.shadow.blurRadius());self.anim.setEndValue(16 if active else 1);self.anim.start()
    def enterEvent(self,event):
        self.animate_hover(True);super().enterEvent(event)
    def leaveEvent(self,event):
        self.animate_hover(False);super().leaveEvent(event)

class RecipeList(QWidget):
    def __init__(self,main,section="Главная"):
        super().__init__(); self.main=main; self.section=section; self.setObjectName("page"); self.compact=False
        root=QVBoxLayout(self); root.setContentsMargins(0,0,0,0)
        self.scroll,body=scrollable(); root.addWidget(self.scroll)
        top=row()
        headings=QVBoxLayout(); headings.addWidget(label("Моя книга рецептов" if section=="Главная" else section,"heading",True))
        headings.addWidget(label("Любимые вкусы, маленькие открытия и рецепты, к которым хочется вернуться." if section=="Главная" else "Найдите нужный рецепт по названию или продуктам.","muted",True)); top.addLayout(headings,1)
        top.addWidget(button("+ Добавить рецепт",lambda:main.open_form(),"primary")); body.addLayout(top)
        if section=="Главная":
            top=row(); top.addWidget(label("Мои коллекции","section")); top.addStretch(); top.addWidget(button("Все коллекции",lambda:main.show_list("Коллекции"),"flat")); body.addLayout(top)
            tiles=row()
            colors=["#334d38","#484737","#4f3b34","#3a473a"] if main.dark else ["#e8ecdd","#eeebd9","#f1e3d9","#e9e7db"]
            for i,name in enumerate(get_collections()[:3]):
                n=sum(r["collection"]==name and not r["is_draft"] for r in main.recipes)
                b=button(f"{name}\n{n} рецептов",lambda name=name:main.show_list(name)); b.setMinimumHeight(63)
                fg="#dce7d4" if main.dark else "#403d32"; b.setStyleSheet(f"background:{colors[i%len(colors)]};border:0;border-radius:8px;text-align:left;font-family:Georgia;font-size:17px;padding:13px;color:{fg};")
                tiles.addWidget(b,1)
            body.addLayout(tiles)
        if section=="Коллекции":
            for name in get_collections():
                count=sum(r["collection"]==name and not r["is_draft"] for r in main.recipes)
                body.addWidget(button(f"{name}   ·   {count} рецептов  →",lambda n=name:main.show_list(n)))
            body.addWidget(button("+ Создать коллекцию",main.create_collection,"primary")); body.addStretch(); return
        filters=row(); self.search=QLineEdit(); self.search.setPlaceholderText("Найти рецепт или ингредиент"); filters.addWidget(self.search,3)
        self.category=combo(["Все категории"]+CATEGORIES); filters.addWidget(self.category,1)
        self.time=combo(["Любое время","До 15 мин","До 30 мин","До 60 мин"]); filters.addWidget(self.time,1)
        self.difficulty=combo(["Любая сложность"]+DIFFICULTIES); filters.addWidget(self.difficulty,1); body.addLayout(filters)
        chips=row(); self.chips=[]
        for cat in ["Все категории","Завтрак","Основное блюдо","Суп","Салат","Десерт"]:
            b=button(cat,lambda c=cat:self.category.setCurrentText(c),"chip"); b.setCheckable(True); chips.addWidget(b); self.chips.append((cat,b))
        chips.addStretch(); body.addLayout(chips)
        line=row(); self.count=label("Все рецепты" if section=="Главная" else "В вашей книге","section"); line.addWidget(self.count,1)
        self.sort=combo(["По порядку","Сначала новые","Быстрые сначала","По названию","Высокие оценки"]); line.addWidget(self.sort)
        self.grid_button=button("",lambda:self.set_view(False)); self.grid_button.setIcon(glyph("grid",main.dark)); self.grid_button.setToolTip("Карточки"); self.list_button=button("",lambda:self.set_view(True));self.list_button.setIcon(glyph("list",main.dark)); self.list_button.setToolTip("Список"); line.addWidget(self.grid_button); line.addWidget(self.list_button); body.addLayout(line)
        self.cards=QWidget(); self.grid=QGridLayout(self.cards); self.grid.setContentsMargins(0,0,0,0); self.grid.setSpacing(13); body.addWidget(self.cards)
        body.addStretch()
        self.search.textChanged.connect(self.refresh); self.category.currentTextChanged.connect(self.refresh); self.time.currentTextChanged.connect(self.refresh); self.difficulty.currentTextChanged.connect(self.refresh); self.sort.currentTextChanged.connect(self.refresh)
        self.query_timer=QTimer(self);self.query_timer.setSingleShot(True);self.query_timer.setInterval(700);self.query_timer.timeout.connect(self.log_search)
        for widget,signal in [(self.search,self.search.textChanged),(self.category,self.category.currentTextChanged),(self.time,self.time.currentTextChanged),(self.difficulty,self.difficulty.currentTextChanged),(self.sort,self.sort.currentTextChanged)]:
            signal.connect(lambda *_:self.query_timer.start())
        self.search.returnPressed.connect(self.log_search)
        self.refresh()
    def set_view(self,compact):
        self.compact=compact; self.refresh()
    def filtered(self):
        return db.search_recipes(self.section,self.search.text(),self.category.currentText(),
            [None,15,30,60][self.time.currentIndex()],self.difficulty.currentText(),self.sort.currentIndex())
    def log_search(self):
        if db.ACTIVE_USER!=self.main.session.user_id:return
        text=self.search.text().strip()
        if not text and self.category.currentIndex()==self.time.currentIndex()==self.difficulty.currentIndex()==self.sort.currentIndex()==0:return
        signature=(text,self.category.currentText(),self.time.currentText(),self.difficulty.currentText(),self.sort.currentText())
        if signature==getattr(self,"last_query",None):return
        self.last_query=signature
        try:db.log_operation("Поиск",f"{text or 'Без текста'} | {signature[1]} | {signature[2]} | {signature[3]} | {signature[4]} | результатов: {len(self.filtered())}")
        except sqlite3.Error:self.main.statusBar().showMessage("Не удалось сохранить историю поиска",3500)
    def refresh(self,*args):
        if not hasattr(self,"grid"): return
        while self.grid.count():
            item=self.grid.takeAt(0)
            widget=item.widget()
            if widget: widget.hide(); widget.setParent(None); widget.deleteLater()
        for cat,b in self.chips: b.setChecked(cat==self.category.currentText())
        try:recipes=self.filtered()
        except sqlite3.Error:
            self.count.setText("Ошибка базы данных");self.grid.addWidget(label("Не удалось загрузить рецепты. Проверьте базу данных.","muted",True),0,0);return
        self.count.setText(("Все рецепты" if self.section=="Главная" else "В вашей книге")+f"  ·  {len(recipes)}")
        cols=1 if self.compact else 3
        for i in range(3): self.grid.setColumnStretch(i,1 if i<cols else 0)
        if not recipes:
            self.grid.addWidget(label("Рецепты не найдены. Измените фильтры или добавьте рецепт.","muted",True),0,0,1,cols)
        for i,r in enumerate(recipes):
            self.grid.addWidget(RecipeCard(r,self.main,self.compact),i//cols,i%cols)

class MainWindow(QMainWindow):
    def __init__(self,controller,session):
        super().__init__();self.controller=controller;self.session=session;self.store=controller.store
        user=self.store.user(session)
        if user["role"]!="user" or db.ACTIVE_USER!=user["id"]:raise ValueError("Личная база не открыта. Сначала войдите в аккаунт.")
        initialize_database()
        self.setWindowTitle("Щепотка — "+user["name"]+" · личная книга"); self.resize(1250,880); self.setMinimumSize(950,650); self.dark=get_setting("theme","light")=="dark"; self.setStyleSheet(theme_style(self.dark))
        self.cook_timer=CookTimer(self); self.cook_timer.finished.connect(self.timer_finished);self.cook_timer.changed.connect(self.timer_status)
        self.recipes=get_all_recipes(); self.section="Главная"; self.previous_section="Главная"
        central=QWidget(); self.setCentralWidget(central); outer=QHBoxLayout(central); outer.setContentsMargins(0,0,0,0); outer.setSpacing(0)
        self.sidebar=QFrame(); self.sidebar.setObjectName("sidebar")
        self.side_scroll=QScrollArea(); self.side_scroll.setFrameShape(QFrame.Shape.NoFrame);self.side_scroll.setWidgetResizable(True);self.side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.side_scroll.setFixedWidth(224);self.side_scroll.setWidget(self.sidebar);outer.addWidget(self.side_scroll)
        self.side=QVBoxLayout(self.sidebar); self.side.setContentsMargins(13,17,13,12); self.side.setSpacing(4)
        self.stack=QStackedWidget(); outer.addWidget(self.stack,1); self.timer_label=label("","muted"); self.statusBar().addPermanentWidget(self.timer_label)
        self.show_list("Главная")
    def refresh_sidebar(self):
        while self.side.count():
            item=self.side.takeAt(0)
            widget=item.widget()
            if widget: widget.hide(); widget.setParent(None); widget.deleteLater()
            elif item.layout():
                ll=item.layout()
                while ll.count():
                    q=ll.takeAt(0).widget()
                    if q:q.hide();q.setParent(None);q.deleteLater()
                ll.deleteLater()
        brand=row(); ico=QLabel();ico.setPixmap(glyph("leaf",self.dark).pixmap(26,26));brand.addWidget(ico);brand.addWidget(label("Щепотка","logo"),1);self.side.addLayout(brand)
        self.side.addWidget(label("ВАША КУЛИНАРНАЯ КНИГА","tiny")); self.side.addSpacing(7)
        user=self.store.user(self.session)
        p=button(user["name"],lambda:self.navigate("Профиль"),"nav");p.setIcon(glyph("person",self.dark));p.setIconSize(QSize(20,20));p.setToolTip(user["email"]);p.setCheckable(True);p.setChecked(self.section=="Профиль");self.side.addWidget(p);self.side.addSpacing(4)
        nav=[("Главная","Моя книга","home"),("Все рецепты","Все рецепты","book"),("Избранное","Избранное","heart"),("Хочу приготовить","Хочу приготовить","bookmark"),("Черновики","Черновики","draft"),("ИИ-подбор","ИИ-подбор","ai"),("Календарь","Календарь","calendar"),("Покупки","Список покупок","cart"),("Таймер","Кухонный таймер","clock"),("История","История просмотров","clock"),("История операций","История операций","draft"),("Статистика","Статистика","chart"),("Отчёты","Отчёты и экспорт","file"),("Настройки","Настройки","gear")]
        for section,name,icon in nav:
            count={"Все рецепты":sum(not r["is_draft"] for r in self.recipes),"Избранное":sum(r["is_favorite"] and not r["is_draft"] for r in self.recipes),"Хочу приготовить":sum(r["is_planned"] and not r["is_draft"] for r in self.recipes),"Черновики":sum(r["is_draft"] for r in self.recipes)}.get(section)
            if count is not None: name+=f"  ·  {count}"
            b=button(name,lambda s=section:self.navigate(s),"nav"); b.setIcon(glyph(icon,self.dark));b.setIconSize(QSize(19,19)); b.setCheckable(True); b.setChecked(section==self.section); self.side.addWidget(b)
        self.side.addSpacing(9); self.side.addWidget(label("МОИ КОЛЛЕКЦИИ","tiny"))
        for name in get_collections():
            b=button("•  "+name,lambda n=name:self.show_list(n),"nav"); b.setCheckable(True); b.setChecked(self.section==name); self.side.addWidget(b)
        self.side.addWidget(button("+ Создать коллекцию",self.create_collection,"flat"));self.side.addStretch(1);b=button("Выйти из аккаунта",self.logout,"nav");b.setIcon(glyph("logout",self.dark));self.side.addWidget(b)
        
    def busy(self):
        page=self.stack.currentWidget() if hasattr(self,"stack") else None
        job=getattr(page,"_mail_job",None)
        if job and job.isRunning():
            self.statusBar().showMessage("Дождитесь завершения отправки письма.",3000);return True
        return False
    def set_page(self,page):
        if self.busy():page.deleteLater();return
        current=self.stack.currentWidget(); self.stack.addWidget(page); self.stack.setCurrentWidget(page)
        if current:
            if hasattr(current,"query_timer"):current.query_timer.stop()
            self.stack.removeWidget(current);current.hide();current.setParent(None);current.deleteLater()
    def show_list(self,section="Главная"):
        if self.busy():return
        self.store.user(self.session)
        self.section=section; self.previous_section=section; self.recipes=get_all_recipes(); self.refresh_sidebar(); self.set_page(RecipeList(self,section))
    def show_ai(self):
        if self.busy():return
        self.store.user(self.session)
        self.section="ИИ-подбор"; self.previous_section=self.section; self.recipes=get_all_recipes(); self.refresh_sidebar(); self.set_page(AIPage(self))
    def navigate(self,section):
        if self.busy():return
        self.store.user(self.session)
        if section=="ИИ-подбор":self.show_ai()
        elif section in EXTRA_PAGES:
            self.section=section;self.previous_section=section;self.recipes=get_all_recipes();self.refresh_sidebar();self.set_page(EXTRA_PAGES[section](self))
        else:self.show_list(section)
    def apply_theme(self):
        self.setStyleSheet(theme_style(self.dark))
    def change_theme(self,dark):
        self.dark=dark;set_setting("theme","dark" if dark else "light");self.apply_theme();self.refresh_sidebar()
    def back(self):
        self.navigate(self.previous_section)
    def timer_status(self,seconds,running):
        self.timer_label.setText(f"Таймер  {seconds//60:02}:{seconds%60:02}" if seconds else "")
    def timer_finished(self):
        QApplication.beep();self.statusBar().showMessage("Кухонный таймер: время вышло!",12000)
    def open_timer(self,minutes):
        self.cook_timer.set_seconds(int(minutes)*60);self.navigate("Таймер")

    def open_form(self,recipe=None):
        if self.busy():return
        self.store.user(self.session)
        self.set_page(RecipeForm(self,recipe))
    def open_recipe_details(self,recipe,record=True):
        if self.busy():return
        self.store.user(self.session)
        current=get_recipe(recipe["id"])
        if current:
            if record:track_view(current["id"])
            self.set_page(RecipeDetailsDialog(current,self))
    def change_favorite(self,recipe_id):
        toggle_favorite(recipe_id); self.recipes=get_all_recipes(); self.refresh_sidebar()
        page=self.stack.currentWidget()
        if isinstance(page,RecipeList): page.refresh()
    def remove_recipe(self,recipe_id):
        if QMessageBox.question(self,"Удаление","Удалить рецепт? Это действие нельзя отменить.",
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:
            delete_recipe(recipe_id); self.back(); self.statusBar().showMessage("Рецепт удалён",3000)
    def create_collection(self):
        name,ok=QInputDialog.getText(self,"Новая коллекция","Название коллекции")
        if ok:
            try: add_collection(name); self.show_list(name.strip())
            except Exception as e: QMessageBox.warning(self,"Коллекция",str(e))

    def open_reports(self,analysis_id=None):
        if self.busy():return
        self.store.user(self.session);self.section="Отчёты";self.previous_section=self.section
        self.refresh_sidebar();self.set_page(ReportsPage(self,analysis_id))
    def logout(self):
        if self.busy():return
        if QMessageBox.question(self,"Выход","Выйти из аккаунта и вернуться на страницу входа?")==QMessageBox.StandardButton.Yes:
            self.controller.logout()
    def closeEvent(self,event):
        if self.busy():event.ignore();return
        current=self.stack.currentWidget()
        if hasattr(current,"query_timer"):current.query_timer.stop()
        self.cook_timer.set_seconds(0)
        # В нормальном запуске контроллер завершает сеанс и деактивирует базу.
        if self.controller.main is self:self.controller.finish()
        super().closeEvent(event)

def launch(mail_config=None):
    from app_controller import AppController
    app=QApplication(sys.argv);app.setApplicationName("Щепотка")
    controller=AppController(mail_config=mail_config);controller.start();return app.exec()

if __name__=="__main__":
    sys.exit(launch())
