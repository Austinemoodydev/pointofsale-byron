import csv
from io import BytesIO, StringIO
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def flatten_report_data(data, prefix=""):
    rows=[]
    if isinstance(data,dict):
        for key,value in data.items():
            label=f"{prefix}.{key}" if prefix else str(key)
            rows.extend(flatten_report_data(value,label))
    elif isinstance(data,list):
        if not data:rows.append((prefix,""))
        else:
            for index,value in enumerate(data,start=1):rows.extend(flatten_report_data(value,f"{prefix}[{index}]"))
    else:rows.append((prefix,"" if data is None else str(data)))
    return rows


def build_scheduled_csv(*,title,business_name,report,date_from=None,date_to=None):
    output=StringIO();writer=csv.writer(output)
    writer.writerows([[business_name],[title],["Date From",date_from or ""],["Date To",date_to or ""],[],["Field","Value"]])
    writer.writerows(flatten_report_data(report))
    return output.getvalue().encode("utf-8-sig")


def build_scheduled_xlsx(*,title,business_name,report,date_from=None,date_to=None):
    workbook=Workbook();sheet=workbook.active;sheet.title="Report"
    sheet["A1"]=business_name;sheet["A1"].font=Font(bold=True,size=16)
    sheet["A2"]=title;sheet["A2"].font=Font(bold=True,size=13)
    sheet["A4"]="Date From";sheet["B4"]=str(date_from) if date_from else "All"
    sheet["A5"]="Date To";sheet["B5"]=str(date_to) if date_to else "All"
    sheet["A7"]="Field";sheet["B7"]="Value";sheet["A7"].font=Font(bold=True);sheet["B7"].font=Font(bold=True)
    for row_number,(field,value) in enumerate(flatten_report_data(report),start=8):
        sheet.cell(row=row_number,column=1,value=field);sheet.cell(row=row_number,column=2,value=value)
    sheet.column_dimensions["A"].width=55;sheet.column_dimensions["B"].width=40
    for row in sheet.iter_rows():
        for cell in row:cell.alignment=Alignment(vertical="top",wrap_text=True)
    output=BytesIO();workbook.save(output);return output.getvalue()


def build_scheduled_pdf(*,title,business_name,report,date_from=None,date_to=None):
    buffer=BytesIO();document=SimpleDocTemplate(buffer,pagesize=landscape(A4),rightMargin=12*mm,leftMargin=12*mm,topMargin=12*mm,bottomMargin=12*mm,title=title)
    styles=getSampleStyleSheet();story=[Paragraph(escape(str(business_name)),styles["Title"]),Paragraph(escape(title),styles["Heading2"]),Spacer(1,4*mm),Paragraph(f"Period: {date_from or 'All'} to {date_to or 'All'}",styles["Normal"]),Spacer(1,5*mm)]
    rows=[["Field","Value"]]
    for field,value in flatten_report_data(report):rows.append([Paragraph(escape(str(field)),styles["Normal"]),Paragraph(escape(str(value)),styles["Normal"])])
    table=Table(rows,colWidths=[125*mm,135*mm],repeatRows=1)
    table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#E2E8F0")),("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),("GRID",(0,0),(-1,-1),.4,colors.HexColor("#CBD5E1")),("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),5),("RIGHTPADDING",(0,0),(-1,-1),5),("TOPPADDING",(0,0),(-1,-1),4),("BOTTOMPADDING",(0,0),(-1,-1),4)]))
    story.append(table);document.build(story);return buffer.getvalue()


def build_scheduled_export(*,export_format,title,business_name,report,date_from=None,date_to=None):
    common={"title":title,"business_name":business_name,"report":report,"date_from":date_from,"date_to":date_to}
    if export_format=="csv":return build_scheduled_csv(**common),"csv"
    if export_format=="xlsx":return build_scheduled_xlsx(**common),"xlsx"
    if export_format=="pdf":return build_scheduled_pdf(**common),"pdf"
    raise ValueError("Unsupported export format.")
