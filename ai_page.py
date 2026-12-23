from PySide6.QtWidgets import (QWidget,QVBoxLayout,QLineEdit,QSpinBox,QTableWidget,QTableWidgetItem,
    QHeaderView,QAbstractItemView,QMessageBox,QProgressBar,QDialog,QListWidget,QListWidgetItem,QStyledItemDelegate,QStyle)
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QColor,QPen,QFont
from html import escape
from database import get_all_recipes, DIFFICULTIES,save_analysis
from recommender import rank_recipes
from extras import shopping_add
from ui import label,button,panel,row,combo,scrollable

BEST_ROLE=int(Qt.ItemDataRole.UserRole)+1
MISSING_ROLE=BEST_ROLE+1

class ResultsDelegate(QStyledItemDelegate):
    """Собственная отрисовка исключает красную системную подсветку Windows."""
    def __init__(self,page):
        super().__init__(page.table);self.page=page
    def paint(self,painter,option,index):
        dark=bool(self.page.main.dark)
        selected=bool(option.state & QStyle.StateFlag.State_Selected)
        best=bool(index.data(BEST_ROLE));missing=bool(index.data(MISSING_ROLE))
        r=option.rect;col=index.column()
        bg=("#354e39" if dark else "#e7efdf") if best else ("#303f32" if dark else "#f0f2e9") if index.row()%2 else ("#2a352c" if dark else "#fffdf8")
        if selected and not best:bg="#405a42" if dark else "#e4ebdf"
        text="#edf1e7" if dark else "#34382f"
        if col==5:text=("#ffb4aa" if dark else "#a52d2d") if missing else ("#c9e2b7" if dark else "#46643b")
        painter.save();painter.setClipRect(r);painter.fillRect(r,QColor(bg))
        if col==1:
            try:score=float(index.data(Qt.ItemDataRole.DisplayRole))
            except (ValueError,TypeError):score=0
            track=QRectF(r.adjusted(8,8,-8,-8))
            painter.setPen(Qt.PenStyle.NoPen);painter.setBrush(QColor("#49634a" if dark else "#dde6d4"));painter.drawRoundedRect(track,4,4)
            fill=QRectF(track);fill.setWidth(track.width()*max(0,min(100,score))/100)
            painter.setBrush(QColor("#73966a" if dark else "#a9c19a"));painter.drawRoundedRect(fill,4,4)
        font=QFont(option.font);font.setBold(best and col in (0,1))
        painter.setFont(font);painter.setPen(QColor(text))
        value=str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        if best and col==0:value="★  "+value
        alignment=Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignHCenter if col in (1,2,3) else Qt.AlignmentFlag.AlignLeft)
        tr=r.adjusted(9,0,-8,0);value=painter.fontMetrics().elidedText(value,Qt.TextElideMode.ElideRight,max(1,tr.width()))
        painter.drawText(tr,alignment,value)
        if best or selected:
            painter.setPen(QPen(QColor("#9dbb8c" if dark else "#77966b"),2 if best else 1))
            painter.drawLine(r.left(),r.top()+1,r.right(),r.top()+1);painter.drawLine(r.left(),r.bottom()-1,r.right(),r.bottom()-1)
            if col==0:painter.drawLine(r.left()+1,r.top(),r.left()+1,r.bottom())
            if col==index.model().columnCount()-1:painter.drawLine(r.right()-1,r.top(),r.right()-1,r.bottom())
        painter.restore()

class AIPage(QWidget):
    def __init__(self,main):
        super().__init__(); self.main=main; self.setObjectName("page"); self.results=[];self.analysis_id=None;self.selected_ids=None
        root=QVBoxLayout(self); root.setContentsMargins(0,0,0,0)
        area,body=scrollable(); root.addWidget(area)
        body.addWidget(label("Что приготовить?","heading"))
        body.addWidget(label("Умный подбор рецептов по продуктам, времени, сложности и личным оценкам.","muted",True))
        top=row(); body.addLayout(top)
        box,l=panel("Ваши продукты"); top.addWidget(box,6)
        self.products=QLineEdit(); self.products.setPlaceholderText("Например: помидоры, макароны, базилик"); l.addWidget(self.products)
        l.addWidget(label("Введите названия через запятую. Количество продуктов модель не проверяет.","muted",True))
        r=row(); r.addWidget(label("До, минут")); self.time=QSpinBox(); self.time.setRange(1,1440); self.time.setValue(30); r.addWidget(self.time)
        r.addWidget(label("Сложность")); self.difficulty=combo(["Любая"]+DIFFICULTIES); r.addWidget(self.difficulty,1); l.addLayout(r)
        self.choose=button("Варианты: все рецепты",self.choose_recipes);l.addWidget(self.choose)
        l.addWidget(button("Подобрать рецепты",self.calculate,"primary")); l.addStretch(); self.products.returnPressed.connect(self.calculate)
        box,l=panel("Веса критериев"); top.addWidget(box,4)
        self.weights=[]
        for n,v in [("Наличие продуктов",60),("Время приготовления",25),("Сложность",15),("Личные оценки",0)]:
            r=row(); r.addWidget(label(n),1); sb=QSpinBox(); sb.setRange(0,100); sb.setValue(v); r.addWidget(sb); l.addLayout(r); self.weights.append(sb)
        l.addWidget(label("Веса нормируются до 100%. Личные оценки: поставьте вес больше нуля для персонального подбора. Лимит времени — мягкий критерий.","muted",True))
        self.summary=label("Введите продукты и нажмите «Подобрать рецепты».","section",True); body.addWidget(self.summary)
        self.table=QTableWidget(0,6); self.table.setHorizontalHeaderLabels(["Рецепт","Баллы / 100","Продукты","Время","Сложность","Не хватает"])
        self.table.verticalHeader().hide(); self.table.setAlternatingRowColors(True); self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(5,QHeaderView.ResizeMode.Stretch)
        self.table.setItemDelegate(ResultsDelegate(self)); self.table.setMinimumHeight(230); self.table.itemSelectionChanged.connect(self.explain); self.table.cellDoubleClicked.connect(lambda r,c:self.open_selected()); body.addWidget(self.table)
        box,l=panel("Почему этот результат?"); body.addWidget(box)
        self.details=label("После расчёта выберите рецепт в таблице.","",True); l.addWidget(self.details)
        self.bars=[]
        for name in ["Наличие продуктов","Время","Сложность","Предпочтения"]:
            rr=row();rr.addWidget(label(name,"muted"),1);bar=QProgressBar();bar.setRange(0,100);bar.setValue(0);rr.addWidget(bar,2);l.addLayout(rr);self.bars.append(bar)
        self.subs=label("","muted",True);l.addWidget(self.subs)
        self.shopping_button=button("Добавить недостающие продукты в покупки",self.add_shopping);self.shopping_button.setEnabled(False);l.addWidget(self.shopping_button)
        self.open_button=button("Открыть выбранный рецепт",self.open_selected,"primary"); self.open_button.setEnabled(False); l.addWidget(self.open_button)
        self.report_button=button("Просмотреть и экспортировать результат",self.open_report);self.report_button.setEnabled(False);l.addWidget(self.report_button)
        body.addWidget(label("Модель: k ближайших соседей (k=1) по символьным n-граммам. Обучается на вариантах названий продуктов и ингредиентах из базы. Оценка = сумма взвешенных нормированных критериев. Это подбор идей, а не проверка наличия нужного количества, аллергенов или безопасности продуктов.","muted",True))
        body.addStretch()
    def choose_recipes(self):
        dlg=QDialog(self);dlg.setWindowTitle("Сравнение вариантов");dlg.resize(520,450);layout=QVBoxLayout(dlg)
        layout.addWidget(label("Выберите рецепты для сравнения","section",True))
        items=QListWidget();layout.addWidget(items)
        for r in get_all_recipes():
            if r["is_draft"]:continue
            item=QListWidgetItem(r["title"]);item.setData(Qt.ItemDataRole.UserRole,r["id"]);item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable);item.setCheckState(Qt.CheckState.Checked if self.selected_ids is None or r["id"] in self.selected_ids else Qt.CheckState.Unchecked);items.addItem(item)
        def all_set(state):
            for i in range(items.count()):items.item(i).setCheckState(state)
        rr=row();rr.addWidget(button("Все",lambda:all_set(Qt.CheckState.Checked)));rr.addWidget(button("Снять все",lambda:all_set(Qt.CheckState.Unchecked)));layout.addLayout(rr)
        layout.addWidget(button("Подтвердить",dlg.accept,"primary"))
        if dlg.exec():
            ids={items.item(i).data(Qt.ItemDataRole.UserRole) for i in range(items.count()) if items.item(i).checkState()==Qt.CheckState.Checked}
            if len(ids)<2:QMessageBox.warning(self,"Сравнение","Выберите не менее двух вариантов.");return
            self.selected_ids=None if len(ids)==items.count() else ids
            self.choose.setText("Варианты: все рецепты" if self.selected_ids is None else f"Варианты: выбрано {len(ids)}")
    def open_report(self):
        if self.analysis_id:self.main.open_reports(self.analysis_id)
    def calculate(self):
        try:
            recipes=get_all_recipes()
            if self.selected_ids is not None:recipes=[r for r in recipes if r["id"] in self.selected_ids]
            weights=tuple(w.value() for w in self.weights)
            self.results=rank_recipes(recipes,self.products.text(),self.time.value(),self.difficulty.currentText(),weights)
            self.analysis_id=save_analysis(self.products.text(),self.time.value(),self.difficulty.currentText(),weights,self.results)
            self.report_button.setEnabled(True)
        except ValueError as e:
            QMessageBox.warning(self,"Проверьте ввод",str(e)); return
        self.table.setRowCount(0); self.table.setRowCount(len(self.results))
        for i,res in enumerate(self.results):
            r=res["recipe"]
            vals=[r["title"],f"{res['score']:.1f}",f"{len(res['matched'])}/{len(res['matched'])+len(res['missing'])} ({res['coverage']:.0%})",f"{r['cooking_time']} мин",r["difficulty"],", ".join(res["missing"]) or "Всё есть"]
            for j,v in enumerate(vals):
                item=QTableWidgetItem(v); item.setToolTip(v); item.setData(BEST_ROLE,i==0 and any(x["matched"] for x in self.results));item.setData(MISSING_ROLE,j==5 and bool(res["missing"]));self.table.setItem(i,j,item)
            self.table.setRowHeight(i,38)
            if i==0 and any(x["matched"] for x in self.results):
                for j in range(6):
                    item=self.table.item(i,j);item.setToolTip("Лучший вариант · "+item.text())
        if self.results:
            best=self.results[0]
            self.summary.setText(f"Лучший вариант: {best['recipe']['title']} — {best['score']:.1f} / 100" if any(x["matched"] for x in self.results) else "Совпадений по продуктам нет. Рецепты ниже потребуют покупки продуктов.")
            self.table.selectRow(0); self.explain()
        else:
            self.summary.setText("В книге пока нет подходящих записей."); self.details.setText("Добавьте рецепты с ингредиентами."); self.open_button.setEnabled(False);self.shopping_button.setEnabled(False)
    def explain(self):
        n=self.table.currentRow()
        if not 0<=n<len(self.results): self.open_button.setEnabled(False); self.shopping_button.setEnabled(False); return
        x=self.results[n]; r=x["recipe"]; w=x["weights"]
        recognized="; ".join(f"{raw} → {name}" + (f" ({sim:.0%} сходства)" if sim>=.58 else " (точное написание; неизвестный вариант)") for raw,name,sim in x["recognized"])
        pref=f" + {w[3]:.3f} × {x['preference']:.2f}" if len(w)>3 else ""
        details=(f"Совпадают: {', '.join(x['matched']) or 'нет'}. Не хватает: {', '.join(x['missing']) or 'ничего'}.\n"
            f"Продукты: {x['coverage']:.0%}; время: {r['cooking_time']} мин ({'в пределах' if x['within_time'] else 'дольше'} лимита); сложность: {r['difficulty']}.\n"
            f"Баллы = 100 × ({w[0]:.3f} × {x['coverage']:.2f} + {w[1]:.3f} × {x['time']:.2f} + {w[2]:.3f} × {x['difficulty']:.2f}{pref}) = {x['score']:.1f}.\n"
            f"Предпочтение: {x['preference']:.0%} ({x['preference_source']}). Распознавание ML: {recognized}.")
        missing=escape(", ".join(x["missing"]) or "ничего")
        html=escape(details).replace("\n","<br>")
        if x["missing"]:html=html.replace("Не хватает: "+missing+".","Не хватает: <span style='color:"+("#ffb4aa" if self.main.dark else "#a52d2d")+"'>"+missing+"</span>.",1)
        self.details.setTextFormat(Qt.TextFormat.RichText);self.details.setText(html)
        for bar,value in zip(self.bars,(x["coverage"],x["time"],x["difficulty"],x["preference"])):bar.setValue(round(100*value))
        self.subs.setText("Возможные замены (проверьте, подходят ли к блюду): "+", ".join(f"{a} → {b}" for a,b in x["substitutions"]) if x["substitutions"] else "Подходящих замен из введённых продуктов нет.")
        self.shopping_button.setEnabled(bool(x["missing"]))
        self.open_button.setEnabled(True)
    def add_shopping(self):
        n=self.table.currentRow()
        if 0<=n<len(self.results):
            count=shopping_add(self.results[n]["missing"],"ИИ-подбор")
            self.main.statusBar().showMessage(f"Добавлено в список покупок: {count}",4000)
    def open_selected(self):
        n=self.table.currentRow()
        if 0<=n<len(self.results): self.main.open_recipe_details(self.results[n]["recipe"])
