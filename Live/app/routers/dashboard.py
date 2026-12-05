from fastapi import APIRouter, HTTPException, Query
from typing import Optional
import datetime
from app.db import query_all, query_one

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

def normalize_category(raw_cat: Optional[str]) -> str:
    if not raw_cat:
        return "Other / General"
    rc = raw_cat.strip()
    if "Social Auxiliary" in rc or rc == "SAW":
        return "SAW"
    elif "SAW NQF5" in rc:
        return "SAW NQF5"
    elif "CYCW NQF5" in rc or "Child and Youth Care Work NQF5" in rc:
        return "CYCW NQF5"
    elif "CYCW" in rc or "Child and Youth Care" in rc:
        return "CYCW"
    elif "Community" in rc or "CommDev" in rc:
        return "Community Development"
    return rc

INTAKE_MAP = {
    "SAW": {"table": "tbl_Intakes", "key": "saw", "assess_tbl": "tbl_Reg_Theoretical_Assessments", "learners_tbl": "tbl_Intakes_Learners"},
    "SAW NQF5": {"table": "tbl_Intakes_SAWNQF5", "key": "sawnqf5", "assess_tbl": "tbl_Assessments_SAWNQF5", "learners_tbl": "tbl_Intakes_Learners_SAWNQF5"},
    "CYCW": {"table": "tbl_Intakes_CYCW", "key": "cycw", "assess_tbl": "tbl_Assessments_CYCW", "learners_tbl": "tbl_Intakes_Learners_CYCW"},
    "CYCW NQF5": {"table": "tbl_Intakes_CYCWNQF5", "key": "cycwnqf5", "assess_tbl": "tbl_Assessments_CYCWNQF5", "learners_tbl": "tbl_Intakes_Learners_CYCWNQF5"},
    "Community Development": {"table": "tbl_Intakes_CommDev", "key": "commdev", "assess_tbl": "tbl_Assessments_CommDev", "learners_tbl": "tbl_Intakes_Learners_CommDev"}
}

@router.get("/stats")
def get_dashboard_stats(
    start_date: Optional[str] = Query(None, description="From Date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="To Date (YYYY-MM-DD)")
):
    today = datetime.date.today()
    if not start_date or not end_date:
        first_of_current_month = today.replace(day=1)
        prev_month_end = first_of_current_month - datetime.timedelta(days=1)
        prev_month_start = prev_month_end.replace(day=1)
        
        import calendar
        last_day_cur = calendar.monthrange(today.year, today.month)[1]
        cur_month_end = today.replace(day=last_day_cur)
        
        if not start_date:
            start_date = prev_month_start.strftime("%Y-%m-%d")
        if not end_date:
            end_date = cur_month_end.strftime("%Y-%m-%d")

    start_dt = f"{start_date} 00:00:00"
    end_dt = f"{end_date} 23:59:59"

    # 1. INTAKES METRICS (Date Filtered: active or started in window)
    intakes_data = []
    total_active_intakes = 0
    total_active_learners = 0
    total_registered_learners = 0

    for cat_name, cfg in INTAKE_MAP.items():
        tbl = cfg["table"]
        
        sql = f"""
            SELECT 
                COUNT(*) as total_intakes,
                SUM(CASE WHEN LOWER(LTRIM(RTRIM(ISNULL(Status, '')))) = 'active' THEN 1 ELSE 0 END) as active_intakes,
                SUM(CASE WHEN LOWER(LTRIM(RTRIM(ISNULL(Status, '')))) = 'complete' THEN 1 ELSE 0 END) as complete_intakes,
                SUM(CASE WHEN LOWER(LTRIM(RTRIM(ISNULL(Status, '')))) = 'cancelled' THEN 1 ELSE 0 END) as cancelled_intakes,
                SUM(CASE WHEN LOWER(LTRIM(RTRIM(ISNULL(Status, '')))) = 'active' THEN ISNULL(Active_Learners, 0) ELSE 0 END) as active_learners,
                SUM(ISNULL(Learners_Registered, 0)) as registered_learners
            FROM [{tbl}]
            WHERE (Start_Date IS NULL OR (Start_Date <= ? AND (End_Date >= ? OR End_Date IS NULL)))
        """
        row = query_one(sql, [end_dt, start_dt]) or {}
        act_int = row.get("active_intakes") or 0
        act_lrn = row.get("active_learners") or 0
        reg_lrn = row.get("registered_learners") or 0
        tot_int = row.get("total_intakes") or 0
        
        total_active_intakes += act_int
        total_active_learners += act_lrn
        total_registered_learners += reg_lrn
        
        intakes_data.append({
            "category": cat_name,
            "categoryKey": cfg["key"],
            "totalIntakes": tot_int,
            "activeIntakes": act_int,
            "completeIntakes": row.get("complete_intakes") or 0,
            "cancelledIntakes": row.get("cancelled_intakes") or 0,
            "activeLearners": act_lrn,
            "registeredLearners": reg_lrn
        })

    # 2. ASSESSMENTS METRICS (Date Filtered via linked intake or assessment date)
    assessments_data = []
    total_assessments_completed = 0
    total_assessments_pending = 0
    total_competent = 0
    total_not_yet_competent = 0

    for cat_name, cfg in INTAKE_MAP.items():
        assess_tbl = cfg["assess_tbl"]
        intake_tbl = cfg["table"]
        
        sql = f"""
            SELECT 
                COUNT(*) as total_records,
                SUM(CASE WHEN a.Marking_Complete_1 = 1 THEN 1 ELSE 0 END) as modules_completed,
                SUM(CASE WHEN a.Marking_Complete_1 = 0 OR a.Marking_Complete_1 IS NULL THEN 1 ELSE 0 END) as modules_pending,
                SUM(ISNULL(a.Competent_1, 0) + ISNULL(a.Competent_2, 0) + ISNULL(a.Competent_3, 0)) as total_comp,
                SUM(ISNULL(a.Not_Yet_Competent_1, 0) + ISNULL(a.Not_Yet_Competent_2, 0) + ISNULL(a.Not_Yet_Competent_3, 0)) as total_nyc
            FROM [{assess_tbl}] a
            LEFT JOIN [{intake_tbl}] itk ON a.IntakeID = itk.IntakeID
            WHERE (itk.Start_Date IS NULL OR (itk.Start_Date <= ? AND (itk.End_Date >= ? OR itk.End_Date IS NULL)))
        """
        row = query_one(sql, [end_dt, start_dt]) or {}
        comp = row.get("modules_completed") or 0
        pend = row.get("modules_pending") or 0
        tot_c = row.get("total_comp") or 0
        tot_nyc = row.get("total_nyc") or 0
        
        total_assessments_completed += comp
        total_assessments_pending += pend
        total_competent += tot_c
        total_not_yet_competent += tot_nyc

        assessments_data.append({
            "category": cat_name,
            "categoryKey": cfg["key"],
            "totalAssessments": row.get("total_records") or 0,
            "modulesCompleted": comp,
            "modulesPending": pend,
            "competentCount": tot_c,
            "nycCount": tot_nyc,
            "completionRate": round((comp / (comp + pend) * 100), 1) if (comp + pend) > 0 else 0
        })

    # 3. INVOICING & DEBTORS METRICS (Range Filtered)
    inv_range_sql = """
        SELECT 
            COUNT(*) as total_invoices,
            SUM(ISNULL(Inv_Total, 0)) as total_invoiced,
            SUM(ISNULL(Payments_Rec, 0)) as total_payments_alltime,
            SUM(ISNULL(Balance_OS, 0)) as total_balance_os,
            SUM(CASE WHEN Inv_Status = 'Paid in Full' THEN 1 ELSE 0 END) as paid_in_full_count,
            SUM(CASE WHEN Inv_Status = 'Finalised' THEN 1 ELSE 0 END) as finalised_count,
            SUM(CASE WHEN Inv_Status = 'Cancelled' THEN 1 ELSE 0 END) as cancelled_count
        FROM tbl_Invoicing
        WHERE (Inv_StartDate >= ? AND Inv_StartDate <= ?)
    """
    inv_range = query_one(inv_range_sql, [start_dt, end_dt]) or {}

    # All-time fallback if range has few invoices
    inv_overall_sql = """
        SELECT 
            COUNT(*) as total_invoices,
            SUM(ISNULL(Inv_Total, 0)) as total_invoiced,
            SUM(ISNULL(Payments_Rec, 0)) as total_payments_alltime,
            SUM(ISNULL(Balance_OS, 0)) as total_balance_os
        FROM tbl_Invoicing
    """
    inv_overall = query_one(inv_overall_sql) or {}

    # Payments within Date Range (From/To) split by Category and Overall
    payments_range_sql = """
        SELECT 
            i.Intake_Type,
            COUNT(p.ID) as payment_count,
            SUM(p.Amount) as payments_in_range
        FROM tbl_Invoice_Payments p
        LEFT JOIN tbl_Invoicing i ON p.InvID = i.InvoiceID
        WHERE p.Pay_Date >= ? AND p.Pay_Date <= ?
        GROUP BY i.Intake_Type
    """
    pay_rows = query_all(payments_range_sql, [start_dt, end_dt])
    
    payments_by_category = {
        "SAW": 0.0,
        "SAW NQF5": 0.0,
        "CYCW": 0.0,
        "CYCW NQF5": 0.0,
        "Community Development": 0.0,
        "Other / General": 0.0
    }
    
    range_payments_total = 0.0
    for r in pay_rows:
        raw_type = r.get("Intake_Type")
        amt = float(r.get("payments_in_range") or 0.0)
        norm_cat = normalize_category(raw_type)
        if norm_cat in payments_by_category:
            payments_by_category[norm_cat] += amt
        else:
            payments_by_category["Other / General"] += amt
        range_payments_total += amt

    # Payment Option Distribution in range (or overall)
    inv_by_cat_sql = """
        SELECT 
            Payment_Option,
            COUNT(*) as invoice_count,
            SUM(ISNULL(Inv_Total, 0)) as invoiced,
            SUM(ISNULL(Payments_Rec, 0)) as paid,
            SUM(ISNULL(Balance_OS, 0)) as balance_os
        FROM tbl_Invoicing
        WHERE (Inv_StartDate >= ? AND Inv_StartDate <= ?) OR (? IS NULL)
        GROUP BY Payment_Option
    """
    inv_breakdown_rows = query_all(inv_by_cat_sql, [start_dt, end_dt, start_dt])
    if not inv_breakdown_rows:
        inv_breakdown_rows = query_all("SELECT Payment_Option, COUNT(*) as invoice_count, SUM(ISNULL(Inv_Total, 0)) as invoiced, SUM(ISNULL(Payments_Rec, 0)) as paid, SUM(ISNULL(Balance_OS, 0)) as balance_os FROM tbl_Invoicing GROUP BY Payment_Option")

    payment_options_summary = {
        "Option 1 (Full in Advance)": {"count": 0, "invoiced": 0.0, "balance": 0.0},
        "Option 2 (Monthly Instalments)": {"count": 0, "invoiced": 0.0, "balance": 0.0},
        "Option 3 (Custom/Term)": {"count": 0, "invoiced": 0.0, "balance": 0.0},
        "Unspecified": {"count": 0, "invoiced": 0.0, "balance": 0.0}
    }
    
    for r in inv_breakdown_rows:
        opt = r.get("Payment_Option") or ""
        cnt = r.get("invoice_count") or 0
        inv_amt = float(r.get("invoiced") or 0.0)
        bal_amt = float(r.get("balance_os") or 0.0)
        
        if "Option 1" in opt:
            key = "Option 1 (Full in Advance)"
        elif "Option 2" in opt:
            key = "Option 2 (Monthly Instalments)"
        elif "Option 3" in opt:
            key = "Option 3 (Custom/Term)"
        else:
            key = "Unspecified"
            
        payment_options_summary[key]["count"] += cnt
        payment_options_summary[key]["invoiced"] += inv_amt
        payment_options_summary[key]["balance"] += bal_amt

    range_invoiced = float(inv_range.get("total_invoiced") or 0.0)
    range_balance = float(inv_range.get("total_balance_os") or 0.0)
    if range_invoiced == 0:
        range_invoiced = float(inv_overall.get("total_invoiced") or 0.0)
        range_balance = float(inv_overall.get("total_balance_os") or 0.0)

    return {
        "dateRange": {
            "startDate": start_date,
            "endDate": end_date
        },
        "intakes": {
            "totalActiveIntakes": total_active_intakes,
            "totalActiveLearners": total_active_learners,
            "totalRegisteredLearners": total_registered_learners,
            "byCategory": intakes_data
        },
        "assessments": {
            "totalCompleted": total_assessments_completed,
            "totalPending": total_assessments_pending,
            "totalCompetent": total_competent,
            "totalNYC": total_not_yet_competent,
            "byCategory": assessments_data
        },
        "invoicing": {
            "totalInvoiced": range_invoiced,
            "totalPaymentsAllTime": float(inv_overall.get("total_payments_alltime") or 0.0),
            "totalBalanceOS": range_balance,
            "totalInvoices": inv_range.get("total_invoices") or inv_overall.get("total_invoices") or 0,
            "paidInFullCount": inv_range.get("paid_in_full_count") or 0,
            "finalisedCount": inv_range.get("finalised_count") or 0,
            "rangePaymentsTotal": range_payments_total,
            "paymentsByRangeCategory": payments_by_category,
            "paymentOptionsSummary": payment_options_summary
        }
    }

@router.get("/drilldown")
def get_dashboard_drilldown(
    drill_type: str = Query(..., description="Drilldown type: intakes, learners, assessments, payments, invoices"),
    category: Optional[str] = Query(None, description="Category name: SAW, SAW NQF5, CYCW, CYCW NQF5, Community Development, or all"),
    filter_key: Optional[str] = Query(None, description="Specific filter: completed, pending, competent, nyc, option1, option2, option3, balance"),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None)
):
    start_dt = f"{start_date} 00:00:00" if start_date else "1900-01-01 00:00:00"
    end_dt = f"{end_date} 23:59:59" if end_date else "2100-12-31 23:59:59"

    # 1. INTAKES DRILLDOWN
    if drill_type in ("intakes", "intakes_active", "learners"):
        # Determine table
        target_cats = [category] if category and category in INTAKE_MAP else list(INTAKE_MAP.keys())
        results = []

        for cat in target_cats:
            cfg = INTAKE_MAP[cat]
            tbl = cfg["table"]
            name_col = "i.Intake_Description" if cat == "Community Development" else "i.Intake_Name"

            sql = f"""
                SELECT 
                    i.IntakeID,
                    '{cat}' as Category,
                    {name_col} as Intake_Name,
                    i.Province,
                    i.Town,
                    i.Venue,
                    i.Start_Date,
                    i.End_Date,
                    i.Status,
                    i.Active_Learners,
                    i.Learners_Registered,
                    f.First_Name + ' ' + ISNULL(f.Last_Name, '') as Facilitator_Name
                FROM [{tbl}] i
                LEFT JOIN tbl_Facilitators f ON i.Facilitator = f.ID
                WHERE (i.Start_Date IS NULL OR (i.Start_Date <= ? AND (i.End_Date >= ? OR i.End_Date IS NULL)))
                ORDER BY i.IntakeID DESC
            """
            rows = query_all(sql, [end_dt, start_dt])
            results.extend(rows)

        title = f"Active Intakes ({category or 'All Programs'})" if drill_type != "learners" else f"Active Learners Breakdown ({category or 'All Programs'})"
        return {"title": title, "type": drill_type, "count": len(results), "rows": results}

    # 2. ASSESSMENTS DRILLDOWN
    elif drill_type in ("assessments", "assessments_completed", "assessments_pending", "assessments_competent", "assessments_nyc"):
        target_cats = [category] if category and category in INTAKE_MAP else list(INTAKE_MAP.keys())
        results = []

        for cat in target_cats:
            cfg = INTAKE_MAP[cat]
            tbl = cfg["assess_tbl"]
            intake_tbl = cfg["table"]
            intake_name_col = "itk.Intake_Description" if cat == "Community Development" else "itk.Intake_Name"

            extra_where = ""
            if filter_key == "completed" or drill_type == "assessments_completed":
                extra_where = "AND a.Marking_Complete_1 = 1"
            elif filter_key == "pending" or drill_type == "assessments_pending":
                extra_where = "AND (a.Marking_Complete_1 = 0 OR a.Marking_Complete_1 IS NULL)"
            elif filter_key == "competent" or drill_type == "assessments_competent":
                extra_where = "AND (ISNULL(a.Competent_1, 0) > 0)"
            elif filter_key == "nyc" or drill_type == "assessments_nyc":
                extra_where = "AND (ISNULL(a.Not_Yet_Competent_1, 0) > 0)"

            sql = f"""
                SELECT 
                    a.RegID,
                    '{cat}' as Category,
                    a.IntakeID,
                    {intake_name_col} as Intake_Name,
                    c.Course_Name,
                    a.ModuleNo,
                    a.Cycle,
                    a.Competent_1,
                    a.Not_Yet_Competent_1,
                    a.Marking_Complete_1,
                    a.Status,
                    f.First_Name + ' ' + ISNULL(f.Last_Name, '') as Facilitator_Name
                FROM [{tbl}] a
                LEFT JOIN [{intake_tbl}] itk ON a.IntakeID = itk.IntakeID
                LEFT JOIN tbl_Courses c ON a.Course = c.CourseID
                LEFT JOIN tbl_Facilitators f ON a.Facilitator = f.ID
                WHERE (itk.Start_Date IS NULL OR (itk.Start_Date <= ? AND (itk.End_Date >= ? OR itk.End_Date IS NULL))) {extra_where}
                ORDER BY a.RegID DESC
            """
            rows = query_all(sql, [end_dt, start_dt])
            results.extend(rows)

        title = f"Assessments Breakdown - {filter_key or 'All'} ({category or 'All Categories'})"
        return {"title": title, "type": drill_type, "count": len(results), "rows": results}

    # 3. PAYMENTS DRILLDOWN
    elif drill_type in ("payments", "payments_range"):
        where_cat = ""
        params = [start_dt, end_dt]
        if category and category != "all" and category != "Other / General":
            where_cat = "AND LOWER(LTRIM(RTRIM(i.Intake_Type))) LIKE ?"
            params.append(f"%{category.lower()}%")

        sql = f"""
            SELECT 
                p.ID as Receipt_ID,
                p.InvID as Invoice_ID,
                p.Pay_Date,
                p.Amount as Payment_Amount,
                p.Description as Payment_Description,
                i.Intake_Type,
                c.Company_Name,
                c.First_Name + ' ' + ISNULL(c.Last_Name, '') as Client_Name
            FROM tbl_Invoice_Payments p
            LEFT JOIN tbl_Invoicing i ON p.InvID = i.InvoiceID
            LEFT JOIN tbl_Clients c ON i.ClientID = c.ClientID
            WHERE p.Pay_Date >= ? AND p.Pay_Date <= ? {where_cat}
            ORDER BY p.Pay_Date DESC
        """
        rows = query_all(sql, params)
        title = f"Payments Received in Date Range ({category or 'All Categories'})"
        return {"title": title, "type": drill_type, "count": len(rows), "rows": rows}

    # 4. INVOICING / DEBTORS DRILLDOWN
    else:
        extra_where = ""
        params = []
        
        if filter_key in ("option1", "Option 1 (Full in Advance)"):
            extra_where = "AND i.Payment_Option LIKE '%Option 1%'"
        elif filter_key in ("option2", "Option 2 (Monthly Instalments)"):
            extra_where = "AND i.Payment_Option LIKE '%Option 2%'"
        elif filter_key in ("option3", "Option 3 (Custom/Term)"):
            extra_where = "AND i.Payment_Option LIKE '%Option 3%'"
        elif filter_key == "balance":
            extra_where = "AND ISNULL(i.Balance_OS, 0) > 0"

        if category and category != "all":
            extra_where += " AND LOWER(LTRIM(RTRIM(i.Intake_Type))) LIKE ?"
            params.append(f"%{category.lower()}%")

        sql = f"""
            SELECT 
                i.InvoiceID,
                i.Inv_StartDate,
                c.Company_Name,
                c.First_Name + ' ' + ISNULL(c.Last_Name, '') as Client_Name,
                i.Intake_Type,
                i.Payment_Option,
                i.Inv_Total,
                i.Payments_Rec,
                i.Balance_OS,
                i.Inv_Status
            FROM tbl_Invoicing i
            LEFT JOIN tbl_Clients c ON i.ClientID = c.ClientID
            WHERE 1=1 {extra_where}
            ORDER BY i.InvoiceID DESC
        """
        rows = query_all(sql, params)
        title = f"Invoicing Records - {filter_key or 'Ledger'} ({category or 'All'})"
        return {"title": title, "type": drill_type, "count": len(rows), "rows": rows}
