import re
from html import escape
from PySide6.QtWidgets import QWidget,QVBoxLayout,QCheckBox,QSpinBox,QMessageBox,QFileDialog
from PySide6.QtGui import QTextDocument
from PySide6.QtPrintSupport import QPrinter,QPrintDialog
from database import toggle,get_recipe
from extras import set_rating,shopping_add
from extra_pages import PlanDialog
from recommender import split_ingredients
from ui import label,button,panel,row,scrollable,FoodPhoto

class RecipeDetailsDialog(QWidget):
    def __init__(self,recipe,main):
        super().__init__(); self.recipe=recipe; self.main=main; self.setObjectName("page")
        root=QVBoxLayout(self); root.setContentsMargins(0,0,0,0)
        area,body=scrollable(); root.addWidget(area)
        top=row(); top.addWidget(label(recipe["title"],"heading",True),1); top.addWidget(button("Редактировать",lambda:main.open_form(recipe),"primary")); body.addLayout(top)
        body.addWidget(label(recipe.get("source") or recipe.get("collection") or recipe["category"],"muted"))
        body.addWidget(FoodPhoto(recipe,260))
        meta=row(); meta.addWidget(label(f"◷ {recipe['cooking_time']} минут    •    {recipe['servings']} порц.    •    {recipe['difficulty']}    •    {recipe['category']}","muted",True),1)
        fav=button("♥ В избранном" if recipe["is_favorite"] else "♡ В избранное",lambda:self.change("is_favorite")); meta.addWidget(fav)
        planned=button("✓ В планах" if recipe["is_planned"] else "Хочу приготовить",lambda:self.change("is_planned")); meta.addWidget(planned); meta.addWidget(button("Распечатать",self.print_recipe)); body.addLayout(meta)
        actionbar=row()
        actionbar.addWidget(label("Ваша оценка:","muted"))
        self.stars=[]
        for i in range(1,6):
            star=button("★" if i<=recipe.get("rating",0) else "☆",lambda n=i:self.rate(n),"flat")
            star.setToolTip(f"Поставить {i} из 5");self.stars.append(star);actionbar.addWidget(star)
        actionbar.addWidget(button("Сбросить",lambda:self.rate(0),"flat"));actionbar.addStretch()
        actionbar.addWidget(button("В календарь",self.plan));actionbar.addWidget(button("Таймер",lambda:main.open_timer(recipe["cooking_time"])))
        actionbar.addWidget(button("Сохранить PDF",self.export_pdf));body.addLayout(actionbar)
        if recipe.get("description"): body.addWidget(label(recipe["description"],"muted",True))
        columns=row(); body.addLayout(columns); left=QVBoxLayout(); right=QVBoxLayout(); columns.addLayout(left,3); columns.addLayout(right,7)
        box,l=panel("Ингредиенты"); left.addWidget(box)
        portions=row(); portions.addWidget(label("Количество порций","muted")); self.servings=QSpinBox(); self.servings.setRange(1,100); self.servings.setValue(recipe["servings"]); portions.addWidget(self.servings); l.addLayout(portions)
        self.items=[]
        for item in re.split(r"[;\n]+",recipe["ingredients"]):
            if item.strip():
                cb=QCheckBox(item.strip()); self.items.append((cb,item.strip())); l.addWidget(cb)
        self.servings.valueChanged.connect(self.scale)
        l.addWidget(button("В список покупок",self.add_missing))
        if recipe.get("notes"):
            box,l=panel("Маленькая хитрость"); left.addWidget(box); l.addWidget(label(recipe["notes"],"",True))
        left.addStretch()
        box,l=panel("Способ приготовления"); right.addWidget(box)
        self.steps=[]
        for line in recipe["instructions"].splitlines():
            if not line.strip(): continue
            text=re.sub(r"^\s*\d+[.)]\s*","",line.strip())
            title, sep, detail=text.partition(". ")
            if not sep or len(title)>55 or not detail.strip():
                title,detail="",text
            index=len(self.steps)+1
            heading=f"{index}. {title}" if title else f"Шаг {index}"
            self.steps.append((heading,detail))
            l.addWidget(label(heading,"good",True))
            l.addWidget(label(detail,"",True))
            l.addSpacing(10)
        if not recipe["instructions"]: l.addWidget(label("Шаги пока не добавлены.","muted"))
        right.addStretch()
        actions=row(); actions.addWidget(button("← Ко всем рецептам",main.back)); actions.addStretch(); actions.addWidget(button("Удалить рецепт",lambda:main.remove_recipe(recipe["id"]),"danger")); body.addLayout(actions)
        body.addStretch()
    def scale(self,value):
        ratio=value/max(1,self.recipe["servings"])
        for cb,original in self.items:
            cb.setText(re.sub(r"\d+(?:[.,]\d+)?",lambda m:format(float(m.group().replace(",","."))*ratio,".3f").rstrip("0").rstrip("."),original,count=1))
    def change(self,key):
        toggle(self.recipe["id"],key); self.main.open_recipe_details(get_recipe(self.recipe["id"]),record=False)
    def rate(self,n):
        set_rating(self.recipe["id"],n);self.recipe["rating"]=n
        for i,b in enumerate(self.stars,1):b.setText("★" if i<=n else "☆")
        self.main.statusBar().showMessage("Оценка сохранена",3000)
    def plan(self):
        if PlanDialog(self.main,recipe=self.recipe).exec():self.main.statusBar().showMessage("Рецепт добавлен в календарь",3500)
    def add_missing(self):
        missing=[cb.text() for cb,original in self.items if not cb.isChecked()]
        count=shopping_add(missing,"Карточка рецепта")
        self.main.statusBar().showMessage(f"В список покупок добавлено: {count}",4000)
    def document(self):
        d=QTextDocument(); r=self.recipe
        ing="<br>".join(escape(cb.text()) for cb,_ in self.items)
        steps="".join(f"<p><b>{escape(h)}</b><br>{escape(t)}</p>" for h,t in self.steps)
        d.setHtml(f"<h1>{escape(r['title'])}</h1><p>{r['cooking_time']} мин • {self.servings.value()} порц.</p><h2>Ингредиенты</h2><p>{ing}</p><h2>Приготовление</h2>{steps}<p>{escape(r.get('notes',''))}</p>")
        return d
    def print_recipe(self):
        printer=QPrinter(); dlg=QPrintDialog(printer,self)
        if dlg.exec():self.document().print_(printer)
    def export_pdf(self):
        path,_=QFileDialog.getSaveFileName(self,"Сохранить рецепт",self.recipe["title"]+".pdf","PDF (*.pdf)")
        if path:
            if not path.lower().endswith(".pdf"):path+=".pdf"
            printer=QPrinter(QPrinter.PrinterMode.HighResolution);printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat);printer.setOutputFileName(path)
            self.document().print_(printer);self.main.statusBar().showMessage("PDF сохранён",4000)
