import csv
from io import BytesIO, StringIO
from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

def _number(value,suffix=""):
    try:return f"{float(value or 0):,.2f}{suffix}"
    except (TypeError,ValueError):return f"0.00{suffix}"

def build_executive_rows(report):
    s=report.get("summary",{});h=report.get("health",{});r=report.get("reconciliation",{})
    values=[("Net Sales","net_sales"),("Gross Profit","gross_profit"),("Purchases","purchases"),("Accounts Receivable","accounts_receivable"),("Overdue Receivables","overdue_receivables"),("Accounts Payable","accounts_payable"),("Inventory Value","inventory_value"),("Returns","returns"),("Average Sale","average_sale"),("Working Capital Exposure","working_capital_exposure")]
    rows=[(label,_number(s.get(key))) for label,key in values];rows.insert(2,("Gross Margin",_number(s.get("gross_margin"),"%")))
    rows.extend([("Return Rate",_number(s.get("return_rate"),"%")),("Overdue AR Rate",_number(s.get("overdue_ar_rate"),"%")),("Business Health Score",f'{h.get("score",0)}/100'),("Business Health Status",str(h.get("status","")).title()),("AR Reconciled","Yes" if r.get("accounts_receivable") else "No"),("AP Reconciled","Yes" if r.get("accounts_payable") else "No"),("Profitability Reconciled","Yes" if r.get("profitability") else "No")]);return rows

def export_executive_csv(*,report,business_name,date_from=None,date_to=None):
    output=StringIO();writer=csv.writer(output);writer.writerows([[business_name],["Executive Business Performance Report"],["Date From",date_from or ""],["Date To",date_to or ""],[],["Metric","Value"]]);writer.writerows(build_executive_rows(report));writer.writerows([[],["Management Alerts"]])
    for alert in report.get("health",{}).get("alerts",[]) or ["No management alerts."]:writer.writerow([alert])
    response=HttpResponse(output.getvalue(),content_type="text/csv; charset=utf-8");response["Content-Disposition"]='attachment; filename="executive_report.csv"';return response

def export_executive_excel(*,report,business_name,date_from=None,date_to=None):
    workbook=Workbook();sheet=workbook.active;sheet.title="Executive Report";sheet["A1"]=business_name;sheet["A1"].font=Font(bold=True,size=16);sheet["A2"]="Executive Business Performance Report";sheet["A2"].font=Font(bold=True,size=13);sheet["A4"]="Date From";sheet["B4"]=str(date_from) if date_from else "All";sheet["A5"]="Date To";sheet["B5"]=str(date_to) if date_to else "All";sheet.append([]);sheet.append(["Metric","Value"])
    for cell in sheet[7]:cell.font=Font(bold=True)
    for row in build_executive_rows(report):sheet.append(row)
    sheet.append([]);sheet.append(["Management Alerts"])
    for alert in report.get("health",{}).get("alerts",[]) or ["No management alerts."]:sheet.append([alert])
    sheet.column_dimensions["A"].width=34;sheet.column_dimensions["B"].width=24
    for row in sheet.iter_rows():
        for cell in row:cell.alignment=Alignment(vertical="top",wrap_text=True)
    output=BytesIO();workbook.save(output);response=HttpResponse(output.getvalue(),content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");response["Content-Disposition"]='attachment; filename="executive_report.xlsx"';return response

def export_executive_pdf(*,report,business_name,date_from=None,date_to=None):
    buffer=BytesIO();document=SimpleDocTemplate(buffer,pagesize=A4,rightMargin=15*mm,leftMargin=15*mm,topMargin=15*mm,bottomMargin=15*mm,title="Executive Business Performance Report");styles=getSampleStyleSheet();story=[Paragraph(str(business_name),styles["Title"]),Paragraph("Executive Business Performance Report",styles["Heading2"]),Spacer(1,5*mm),Paragraph(f"Period: {date_from or 'All'} to {date_to or 'All'}",styles["Normal"]),Spacer(1,5*mm)]
    table=Table([["Metric","Value"],*build_executive_rows(report)],colWidths=[105*mm,55*mm],repeatRows=1);table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#E2E8F0")),("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),("GRID",(0,0),(-1,-1),.5,colors.HexColor("#CBD5E1")),("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),6),("RIGHTPADDING",(0,0),(-1,-1),6)]));story.extend([table,Spacer(1,8*mm),Paragraph("Management Alerts",styles["Heading2"])])
    for alert in report.get("health",{}).get("alerts",[]) or ["No management alerts."]:story.extend([Paragraph(f"• {alert}",styles["Normal"]),Spacer(1,2*mm)])
    document.build(story);response=HttpResponse(buffer.getvalue(),content_type="application/pdf");response["Content-Disposition"]='attachment; filename="executive_report.pdf"';return response
