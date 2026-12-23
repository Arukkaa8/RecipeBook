"""Общая форма создания и редактирования, встроенная в главное окно."""
import re
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLineEdit,QSpinBox,QFileDialog,QMessageBox)
from PySide6.QtGui import QPixmap
from database import CATEGORIES,DIFFICULTIES,get_collections,save_recipe,import_image
from ui import label,button,panel,row,combo,textedit,scrollable,FoodPhoto

class RecipeForm(QWidget):
    def __init__(self,main,recipe=None):
        super().__init__(); self.main=main; self.recipe=recipe or {}; self.image=self.recipe.get("image","")
        self.new_image=None; self.ingredient_rows=[]; self.step_rows=[]
        self.setObjectName("page")
        root=QVBoxLayout(self); root.setContentsMargins(0,0,0,0)
        area,body=scrollable(); root.addWidget(area)
        top=row(); heading=label("Редактирование рецепта" if recipe else "Новый рецепт","heading",True); top.addWidget(heading,1)
        top.addWidget(button("← К рецептам",main.back)); body.addLayout(top)
        body.addWidget(label("Сохраните любимый вкус в своей книге.","muted"))
        cols=row(); body.addLayout(cols)
        left=QVBoxLayout(); left.setSpacing(13); right=QVBoxLayout(); right.setSpacing(13)
        cols.addLayout(left,7); cols.addLayout(right,3)
        box,l=panel("Основное"); left.addWidget(box)
        l.addWidget(label("Название рецепта *")); self.title=QLineEdit(self.recipe.get("title","")); self.title.setPlaceholderText("Например, паста с томатами и базиликом"); l.addWidget(self.title)
        l.addWidget(label("Краткое описание")); self.description=textedit(self.recipe.get("description",""),"Что делает этот рецепт особенным?",75); l.addWidget(self.description)
        box,l=panel("Ингредиенты"); left.addWidget(box)
        l.addWidget(label("Укажите продукты и количество на выбранное число порций.","muted",True))
        self.ingredients_layout=QVBoxLayout(); l.addLayout(self.ingredients_layout)
        for s in re.split(r"[;\n]+",self.recipe.get("ingredients","")):
            if s.strip(): self.add_ingredient(s.strip())
        if not self.ingredient_rows: self.add_ingredient()
        l.addWidget(button("+ Добавить ингредиент",self.add_ingredient,"flat"))
        box,l=panel("Способ приготовления"); left.addWidget(box)
        self.steps_layout=QVBoxLayout(); l.addLayout(self.steps_layout)
        for s in self.recipe.get("instructions","").splitlines():
            if s.strip(): self.add_step(re.sub(r"^\s*\d+[.)]\s*","",s))
        if not self.step_rows: self.add_step()
        l.addWidget(button("+ Добавить шаг",self.add_step,"flat"))
        box,l=panel("Заметки к рецепту"); left.addWidget(box)
        self.notes=textedit(self.recipe.get("notes",""),"Советы, варианты подачи или замены продуктов",85); l.addWidget(self.notes)
        box,l=panel("Фотография блюда"); right.addWidget(box)
        self.photo_container=QVBoxLayout(); l.addLayout(self.photo_container); self.update_photo()
        l.addWidget(button("Выбрать фотографию",self.choose_photo))
        l.addWidget(button("Удалить фотографию",self.remove_photo,"flat"))
        box,l=panel("О рецепте"); right.addWidget(box)
        l.addWidget(label("Категория")); self.category=combo(CATEGORIES,self.recipe.get("category","Завтрак")); l.addWidget(self.category)
        l.addWidget(label("Время, мин *")); self.time=QSpinBox(); self.time.setRange(1,1440); self.time.setValue(self.recipe.get("cooking_time",30)); l.addWidget(self.time)
        l.addWidget(label("Порции *")); self.servings=QSpinBox(); self.servings.setRange(1,100); self.servings.setValue(self.recipe.get("servings",2)); l.addWidget(self.servings)
        l.addWidget(label("Сложность")); self.difficulty=combo(DIFFICULTIES,self.recipe.get("difficulty","Легко")); l.addWidget(self.difficulty)
        l.addWidget(label("Коллекция")); self.collection=combo(["Без коллекции"]+get_collections(),self.recipe.get("collection") or "Без коллекции"); l.addWidget(self.collection)
        box,l=panel("Источник"); right.addWidget(box)
        l.addWidget(label("Откуда рецепт")); self.source=QLineEdit(self.recipe.get("source","")); self.source.setPlaceholderText("Например, семейный рецепт"); l.addWidget(self.source)
        l.addWidget(label("Ссылка на оригинал")); self.url=QLineEdit(self.recipe.get("source_url","")); self.url.setPlaceholderText("https://…"); l.addWidget(self.url)
        right.addStretch(1)
        actions=row(); actions.addStretch(); actions.addWidget(button("Отмена",main.back)); actions.addWidget(button("Сохранить черновик",lambda:self.save(True))); actions.addWidget(button("Сохранить изменения" if recipe else "Сохранить рецепт",lambda:self.save(False),"primary")); body.addLayout(actions)
    def add_ingredient(self,value=""):
        wrap=QWidget(); h=QHBoxLayout(wrap); h.setContentsMargins(0,0,0,0)
        field=QLineEdit(value); field.setPlaceholderText("Продукт и количество, например мука 150 г")
        h.addWidget(field,1); h.addWidget(button("×",lambda:self.remove_row(wrap,self.ingredient_rows),"flat"))
        self.ingredient_rows.append((wrap,field)); self.ingredients_layout.addWidget(wrap)
    def add_step(self,value=""):
        wrap=QWidget(); h=QHBoxLayout(wrap); h.setContentsMargins(0,0,0,0)
        field=textedit(value,"Опишите действие",72); h.addWidget(field,1); h.addWidget(button("×",lambda:self.remove_row(wrap,self.step_rows),"flat"))
        self.step_rows.append((wrap,field)); self.steps_layout.addWidget(wrap)
    def remove_row(self,wrap,items):
        items[:]=[(w,f) for w,f in items if w is not wrap]; wrap.deleteLater()
    def update_photo(self):
        while self.photo_container.count():
            w=self.photo_container.takeAt(0).widget(); w.hide(); w.setParent(None); w.deleteLater()
        data=dict(self.recipe); data["image"]=self.new_image or self.image
        if not data["image"] and self.recipe.get("image") and not self.new_image: data["id"]=None
        self.photo_container.addWidget(FoodPhoto(data,165))
    def choose_photo(self):
        file,_=QFileDialog.getOpenFileName(self,"Фотография блюда","","Изображения (*.png *.jpg *.jpeg *.webp *.bmp)")
        if file:
            if QPixmap(file).isNull(): QMessageBox.warning(self,"Ошибка","Не удалось открыть изображение."); return
            self.new_image=file; self.update_photo()
    def remove_photo(self):
        self.image="__none__"; self.new_image=None
        self.update_photo()
    def save(self,draft=False):
        data=dict(title=self.title.text().strip(),category=self.category.currentText(),
            ingredients="; ".join(f.text().strip() for _,f in self.ingredient_rows if f.text().strip()),
            cooking_time=self.time.value(),servings=self.servings.value(),
            instructions="\n".join(f.toPlainText().strip() for _,f in self.step_rows if f.toPlainText().strip()),
            image=self.image,description=self.description.toPlainText().strip(),difficulty=self.difficulty.currentText(),
            collection="" if self.collection.currentText()=="Без коллекции" else self.collection.currentText(),
            notes=self.notes.toPlainText().strip(),source=self.source.text().strip(),source_url=self.url.text().strip(),is_draft=int(draft))
        if not data["title"] or (not draft and (not data["ingredients"] or not data["instructions"])):
            QMessageBox.warning(self,"Проверьте поля","Введите название, ингредиенты и способ приготовления (для черновика достаточно названия)."); return
        try:
            if self.new_image: data["image"]=import_image(self.new_image)
            rid=save_recipe(data,self.recipe.get("id"))
        except Exception as e:
            QMessageBox.warning(self,"Не удалось сохранить",str(e)); return
        self.main.show_list("Черновики" if draft else "Все рецепты")
        self.main.statusBar().showMessage("Черновик сохранён" if draft else "Рецепт сохранён",4000)

AddRecipeDialog=RecipeForm
