"""Формирование, предварительный просмотр и экспорт отчётов."""
from datetime import datetime
from pathlib import Path
from collections import Counter
from html import escape
import csv,io,tempfile
import database as db
from extras import history,shopping_list
from PySide6.QtGui import QTextDocument
from PySide6.QtPrintSupport import QPrinter

FORMATS={"PDF":(".pdf","application/pdf"),"CSV":(".csv","text/csv"),"TXT":(".txt","text/plain"),"HTML":(".html","text/html")}

def report_book(user):
    recipes=[r for r in db.get_all_recipes() if not r["is_draft"]]
    rated=[r["rating"] for r in recipes if r["rating"]]
    cats=Counter(r["category"] for r in recipes)
    summary=[f"Пользователь: {user['name']}",f"Всего сохранённых рецептов: {len(recipes)}",
       f"Избранное: {sum(r['is_favorite'] for r in recipes)}",f"Средняя оценка: {sum(rated)/len(rated):.1f}/5" if rated else "Средняя оценка: нет оценок",
       f"Количество просмотров: {sum(r['views'] for r in history())}",f"Товаров в списке покупок: {len(shopping_list())}",
       "Категории: "+", ".join(f"{k}: {v}" for k,v in cats.items())]
    return {"title":"Отчёт по книге рецептов","date":datetime.now().strftime("%d.%m.%Y %H:%M"),"summary":summary,
     "headers":["Рецепт","Категория","Время, мин","Порции","Сложность","Оценка"],
     "rows":[[r["title"],r["category"],r["cooking_time"],r["servings"],r["difficulty"],r["rating"] or "—"] for r in recipes]}

def report_analysis(user,aid):
    a=db.get_analysis(aid)
    if not a:raise ValueError("Сохранённый анализ не найден.")
    ws=a["weights"];results=a["results"]
    facts=[f"Пользователь: {user['name']}",f"Запрос: {a['products']}",f"Лимит времени: {a['time_limit']} мин",
        f"Сложность: {a['difficulty']}",f"Веса критериев: {', '.join(map(str,ws))}",
        f"Лучший вариант: {a['best_title']} — {a['best_score']:.1f} из 100",f"Сравнено вариантов: {a['alternatives']}"]
    if results:
        x=results[0];facts.append("Совпадающие продукты: "+(", ".join(x["matched"]) or "нет"))
        facts.append("Недостающие продукты: "+(", ".join(x["missing"]) or "нет"))
        facts.append("Метод: 1-NN + взвешенная сумма. Проверяются названия, не количество и не аллергены.")
        facts.append("Замены: "+(", ".join(f"{a} → {b}" for a,b in x.get("substitutions",[])) or "нет"))
    return {"title":"Отчёт ИИ-подбора №"+str(aid),"date":a["created_at"],"summary":facts,
        "headers":["Рецепт","Балл","Продукты","Время, мин","Сложность","Не хватает"],
        "rows":[[x["recipe"]["title"],f'{x["score"]:.1f}',f'{x["coverage"]:.0%}',x["recipe"]["cooking_time"],x["recipe"]["difficulty"],", ".join(x["missing"]) or "—"] for x in results]}

def report_html(r):
    esc=lambda x:escape(str(x))
    summaries="".join("<p>"+esc(x)+"</p>" for x in r["summary"])
    head="".join("<th style='background:#e5ecdf;padding:6px;'>"+esc(x)+"</th>" for x in r["headers"])
    rows="".join("<tr>"+"".join("<td style='padding:6px;border:1px solid #e0e5d8'>"+esc(x)+"</td>" for x in row)+"</tr>" for row in r["rows"])
    return f"<html><head><meta charset='UTF-8'></head><body style='font-family:Arial;color:#383c33'><h1 style='color:#4d6948'>{esc(r['title'])}</h1><p>{esc(r['date'])}</p>{summaries}<table cellspacing='0' cellpadding='3' width='100%' border='1' style='border-collapse:collapse;border-color:#d5dbce'><tr>{head}</tr>{rows}</table></body></html>"

def report_text(r):
    return r["title"]+"\n"+r["date"]+"\n\n"+"\n".join(r["summary"])+"\n\n"+" | ".join(r["headers"])+"\n"+"\n".join(" | ".join(map(str,row)) for row in r["rows"])

def spreadsheet_safe(value):
    # Не допустить формул в пользовательских строковых полях CSV.
    if isinstance(value,str) and value.lstrip().startswith(("=","+","-","@")):return "'"+value
    return value

def report_bytes(report,fmt):
    if fmt=="TXT":return report_text(report).encode("utf-8")
    if fmt=="HTML":return report_html(report).encode("utf-8")
    if fmt=="CSV":
        file=io.StringIO();w=csv.writer(file,delimiter=";");w.writerow([spreadsheet_safe(report["title"])])
        w.writerow([report["date"]])
        for summary in report["summary"]:w.writerow([spreadsheet_safe(summary)])
        w.writerow([]);w.writerow(report["headers"])
        for row in report["rows"]:w.writerow([spreadsheet_safe(x) for x in row])
        return file.getvalue().encode("utf-8-sig")
    if fmt=="PDF":
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/"report.pdf"
            printer=QPrinter(QPrinter.PrinterMode.HighResolution);printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat);printer.setOutputFileName(str(output))
            from PySide6.QtGui import QPageLayout,QPageSize
            printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4));printer.setPageOrientation(QPageLayout.Orientation.Landscape)
            doc=QTextDocument();doc.setHtml(report_html(report));doc.print_(printer)
            data=output.read_bytes()
            if not data.startswith(b"%PDF"):raise ValueError("Не удалось сформировать PDF.")
            return data
    raise ValueError("Неизвестный формат.")
