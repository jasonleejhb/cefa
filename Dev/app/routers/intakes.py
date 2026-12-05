from fastapi import APIRouter, HTTPException, Query, Body
from typing import Optional, Dict, Any
from app.db import query_all, query_one, execute_non_query, get_db_cursor
from app.routers.courses import BUILTIN_COURSE_IDS, lookup_course_fee_for_dates

router = APIRouter(prefix="/api/intakes", tags=["intakes"])

INTAKE_CATEGORY_MAP = {
    "saw": {
        "title": "Social Auxiliary Worker (SAW)",
        "short": "SAW",
        "intake_table": "tbl_Intakes",
        "learner_table": "tbl_Intakes_Learners",
        "assessment_table": "tbl_Reg_Theoretical_Assessments",
        "invoice_type": "Social Auxiliary",
        "form_ref": "frm_Intakes",
        "default_course_id": 1
    },
    "sawnqf5": {
        "title": "SAW NQF5",
        "short": "SAW NQF5",
        "intake_table": "tbl_Intakes_SAWNQF5",
        "learner_table": "tbl_Intakes_Learners_SAWNQF5",
        "assessment_table": "tbl_Assessments_SAWNQF5",
        "invoice_type": "SAW NQF5",
        "form_ref": "frm_Intakes_SAWNQF5",
        "default_course_id": 8
    },
    "cycw": {
        "title": "Child & Youth Care Work (CYCW)",
        "short": "CYCW",
        "intake_table": "tbl_Intakes_CYCW",
        "learner_table": "tbl_Intakes_Learners_CYCW",
        "assessment_table": "tbl_Assessments_CYCW",
        "invoice_type": "Child and Youth Care Work",
        "form_ref": "frm_Intakes_CYCW",
        "default_course_id": 7
    },
    "cycwnqf5": {
        "title": "CYCW NQF5",
        "short": "CYCW NQF5",
        "intake_table": "tbl_Intakes_CYCWNQF5",
        "learner_table": "tbl_Intakes_Learners_CYCWNQF5",
        "assessment_table": "tbl_Assessments_CYCWNQF5",
        "invoice_type": "CYCW NQF5",
        "form_ref": "frm_Intakes_CYCWNQF5",
        "default_course_id": 9
    },
    "commdev": {
        "title": "Community Development",
        "short": "Community Development",
        "intake_table": "tbl_Intakes_CommDev",
        "learner_table": "tbl_Intakes_Learners_CommDev",
        "assessment_table": "tbl_Assessments_CommDev",
        "invoice_type": "Community Development",
        "form_ref": "frm_Intakes_CommDev",
        "default_course_id": 4
    }
}


def resolve_intake_category(category: str) -> tuple[str, dict]:
    cat_key = (category or "").lower().strip()
    if cat_key in INTAKE_CATEGORY_MAP:
        cfg = dict(INTAKE_CATEGORY_MAP[cat_key])
        cfg["is_custom"] = False
        cfg["course_id"] = cfg.get("default_course_id")
        return cat_key, cfg

    if cat_key.startswith("course_"):
        try:
            course_id = int(cat_key.split("_", 1)[1])
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid category '{category}'.")
        course = query_one("SELECT CourseID, Course_Name FROM dbo.tbl_Courses WHERE CourseID = ?", [course_id])
        if not course:
            raise HTTPException(status_code=404, detail=f"Course category '{category}' not found.")
        return cat_key, {
            "title": course["Course_Name"],
            "short": course["Course_Name"],
            "intake_table": "tbl_Intakes_Custom",
            "learner_table": "tbl_Intakes_Learners_Custom",
            "assessment_table": "tbl_Assessments_Custom",
            "invoice_type": course["Course_Name"],
            "form_ref": "frm_Intakes",
            "is_custom": True,
            "course_id": course_id,
            "default_course_id": course_id,
        }

    raise HTTPException(status_code=400, detail=f"Invalid category '{category}'.")


def _is_identity_col(table_name: str, col_name: str) -> bool:
    row = query_one(
        "SELECT is_identity FROM sys.columns WHERE object_id = OBJECT_ID(?) AND name = ?",
        [f"dbo.{table_name}", col_name],
    )
    return bool(row and row.get("is_identity"))

COMMON_INTAKE_FIELDS = {
    "Course_Type", "Province", "Town", "Venue", "Venue_Contact_Details",
    "Start_Date", "End_Date", "Status", "Comments", "No_of_Learners_Req",
    "Assessor", "Facilitator", "Mentor", "Moderator", "E_Learning",
    "Payment_Start_Month", "Intake_Fees_Override", "Intake_Fees", "Intake_Deposit"
}

STANDARD_INTAKE_FIELDS = COMMON_INTAKE_FIELDS | {
    "Intake_Name", "Planned_Assess_Date",
    "Cyc1_SMS_Sent", "Cyc2_SMS_Sent", "Cyc3_SMS_Sent",
    "Assessment_History_Sent", "Cert_Attendance_Sent",
    "Stmnt_Results_Sent", "Endorsement_Sent"
}

COMMDEV_INTAKE_FIELDS = COMMON_INTAKE_FIELDS | {
    "Intake_Description", "Intake_Year", "Intake_Month",
    "Intake_Full_Reference", "Mode_of_Learning"
}

LEARNER_ALLOWED_FIELDS = {
    "Status", "Inactive", "Payment_Option", "Contract_Payment", "Invoiced",
    "Welcome_SMS_Sent", "Proof_Reg_Sent", "Assess_History_Forms_Returned",
    "Invoice_First_SMS", "Mentor", "SOWE", "NotionalHrs",
    "Application_Approval_Sent",
    "Cyc1_LogBooks", "Cyc1_WorkBooks", "Cyc1_Oath_Att_Reg",
    "Cyc2_LogBooks", "Cyc2_WorkBooks", "Cyc2_Oath_Att_Reg",
    "Cyc3_LogBooks", "Cyc3_WorkBooks", "Cyc3_Oath_Att_Reg",
    "Cyc4_LogBooks", "Cyc4_WorkBooks", "Cyc4_Oath_Att_Reg",
    "Cyc5_LogBooks", "Cyc5_WorkBooks", "Cyc5_Oath_Att_Reg",
    "Cyc1_Activities", "Cyc1_Att_Reg", "Cyc1_Logbook",
    "Cyc2_Activities", "Cyc2_Att_Reg", "Cyc2_Logbook",
    "Cyc3_Activities", "Cyc3_Att_Reg", "Cyc3_Logbook",
    "Cyc4_Activities", "Cyc4_Att_Reg", "Cyc4_Logbook",
    "Cyc5_Activities", "Cyc5_Att_Reg", "Cyc5_Logbook",
    "Cyc6_Activities", "Cyc6_Att_Reg", "Cyc6_Logbook",
    "Cyc7_Activities", "Cyc7_Att_Reg", "Cyc7_Logbook"
}


def _get_table_columns(table_name: str) -> set:
    rows = query_all(
        "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = ?",
        [table_name]
    )
    return {r["COLUMN_NAME"] for r in rows}


def _refresh_intake_counts(intake_table: str, learner_table: str, intake_id: int):
    sql = f"""
        UPDATE [{intake_table}]
        SET
            Learners_Registered = (SELECT COUNT(*) FROM [{learner_table}] WHERE IntakeID = ?),
            Active_Learners = (SELECT COUNT(*) FROM [{learner_table}] WHERE IntakeID = ? AND (Inactive = 0 OR Inactive IS NULL) AND (Status IS NULL OR LOWER(LTRIM(RTRIM(Status))) = 'active'))
        WHERE IntakeID = ?
    """
    execute_non_query(sql, [intake_id, intake_id, intake_id])


@router.get("/categories")
def get_intake_categories():
    """Return built-in + dynamic course-based categories for Intakes & Assessments menu."""
    categories = [
        {
            "key": k,
            "title": v["title"],
            "short": v["short"],
            "isCustom": False,
            "courseId": v.get("default_course_id"),
        }
        for k, v in INTAKE_CATEGORY_MAP.items()
    ]
    custom_courses = query_all(
        """
        SELECT CourseID, Course_Name
        FROM dbo.tbl_Courses
        WHERE ISNULL(Show_In_Menu, 0) = 1
        ORDER BY CourseID ASC
        """
    )
    for c in custom_courses:
        cid = c["CourseID"]
        if cid in BUILTIN_COURSE_IDS:
            continue
        categories.append({
            "key": f"course_{cid}",
            "title": c["Course_Name"],
            "short": c["Course_Name"],
            "isCustom": True,
            "courseId": cid,
        })
    return {"categories": categories}


@router.get("/lookups")
def get_intake_lookups():
    provinces = [r["Province"] for r in query_all("SELECT Province FROM tbl_Province ORDER BY Province")]
    courses = query_all("SELECT CourseID, Course_Name, [Course_Length(months)] as Course_Length, Modules, Cycles FROM tbl_Courses ORDER BY Course_Name")
    facilitators = query_all("SELECT ID, First_Name, Last_Name, Status FROM tbl_Facilitators ORDER BY First_Name, Last_Name")
    assessors = query_all("SELECT ID, First_Name, Last_Name, Moderator, Status FROM tbl_Assessors ORDER BY First_Name, Last_Name")
    mentors = query_all("SELECT ID, First_Name, Last_Name, Status FROM tbl_Mentors ORDER BY First_Name, Last_Name")
    modes = [r["Mode_Learning"] for r in query_all("SELECT Mode_Learning FROM tbl_Applications_Mode_Learning")]
    inactive_reasons = [r["Reasons"] for r in query_all("SELECT Reasons FROM tbl_Learner_Inactive_Reasons")]

    return {
        "provinces": provinces,
        "courses": courses,
        "facilitators": facilitators,
        "assessors": assessors,
        "moderators": [a for a in assessors if a.get("Moderator")] or assessors,
        "mentors": mentors,
        "modes": modes,
        "inactiveReasons": inactive_reasons,
        "statuses": ["Active", "Complete", "Cancelled"],
        "learnerStatuses": ["Active", "Inactive", "Overdue Fees", "Terminated", "Declined", "Fell Behind Academically"],
        "paymentOptions": ["Option 1", "Option 2", "Option 3"]
    }


@router.get("/learners/search")
def search_available_learners(q: str = Query(..., min_length=1)):
    pattern = f"%{q.strip()}%"
    sql = """
        SELECT TOP 25
            LearnerID, Title, First_Name, Last_Name, ID_Number, Cell, Learner_Email_Address, Status
        FROM tbl_Learners
        WHERE First_Name LIKE ? OR Last_Name LIKE ? OR ID_Number LIKE ? OR Cell LIKE ?
           OR CAST(LearnerID AS NVARCHAR(20)) LIKE ?
        ORDER BY Last_Name ASC, First_Name ASC
    """
    items = query_all(sql, [pattern, pattern, pattern, pattern, pattern])
    return {"items": items}


@router.get("")
def list_intakes(
    category: str = Query("saw", description="Category key: saw, sawnqf5, cycw, cycwnqf5, commdev, or course_<id>"),
    search: Optional[str] = Query(None, description="Search query"),
    status: Optional[str] = Query(None, description="Status filter"),
    sort: Optional[str] = Query("IntakeID", description="Column to sort by"),
    order: Optional[str] = Query("desc", description="Sort order: asc or desc"),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200)
):
    cat_key, config = resolve_intake_category(category)
    table = config["intake_table"]
    name_col = "i.Intake_Description" if cat_key == "commdev" else "i.Intake_Name"

    allowed_sorts = {
        "intakeid": "i.IntakeID",
        "intake_name": name_col,
        "province": "i.Province",
        "town": "i.Town",
        "venue": "i.Venue",
        "start_date": "i.Start_Date",
        "end_date": "i.End_Date",
        "status": "i.Status",
        "active_learners": "i.Active_Learners",
        "learners_registered": "i.Learners_Registered",
        "intake_fees": "i.Intake_Fees"
    }

    sort_column = allowed_sorts.get(sort.lower(), "i.IntakeID")
    sort_direction = "DESC" if order.lower() == "desc" else "ASC"

    where_clauses = ["1=1"]
    params = []

    if config.get("is_custom"):
        where_clauses.append("i.Course_Type = ?")
        params.append(config["course_id"])

    if status and status.lower() != "all":
        where_clauses.append("LOWER(LTRIM(RTRIM(i.Status))) = ?")
        params.append(status.lower().strip())

    if search:
        search_pattern = f"%{search.strip()}%"
        if cat_key == "commdev":
            where_clauses.append("(i.Intake_Description LIKE ? OR i.Intake_Full_Reference LIKE ? OR i.Town LIKE ? OR i.Province LIKE ? OR i.Venue LIKE ?)")
            params.extend([search_pattern, search_pattern, search_pattern, search_pattern, search_pattern])
        else:
            where_clauses.append("(i.Intake_Name LIKE ? OR i.Town LIKE ? OR i.Province LIKE ? OR i.Venue LIKE ?)")
            params.extend([search_pattern, search_pattern, search_pattern, search_pattern])

    where_str = " AND ".join(where_clauses)
    offset = (page - 1) * limit

    count_sql = f"SELECT COUNT(*) FROM [{table}] i WHERE {where_str}"
    count_res = query_one(count_sql, params)
    total_count = list(count_res.values())[0] if count_res else 0

    data_sql = f"""
        SELECT
            i.*,
            {name_col} as Display_Name,
            f.First_Name + ' ' + ISNULL(f.Last_Name, '') as Facilitator_Name,
            a.First_Name + ' ' + ISNULL(a.Last_Name, '') as Assessor_Name,
            m.First_Name + ' ' + ISNULL(m.Last_Name, '') as Mentor_Name
        FROM [{table}] i
        LEFT JOIN tbl_Facilitators f ON i.Facilitator = f.ID
        LEFT JOIN tbl_Assessors a ON i.Assessor = a.ID
        LEFT JOIN tbl_Mentors m ON i.Mentor = m.ID
        WHERE {where_str}
        ORDER BY {sort_column} {sort_direction}
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """

    query_params = params + [offset, limit]
    rows = query_all(data_sql, query_params)

    return {
        "category": cat_key,
        "categoryTitle": config["title"],
        "tableName": table,
        "page": page,
        "limit": limit,
        "total": total_count,
        "items": rows
    }


@router.post("/{category}")
def create_intake(category: str, payload: Dict[str, Any] = Body(...)):
    cat_key, config = resolve_intake_category(category)
    intake_table = config["intake_table"]
    allowed = COMMDEV_INTAKE_FIELDS if cat_key == "commdev" else STANDARD_INTAKE_FIELDS
    valid_cols = _get_table_columns(intake_table)

    data = dict(payload)
    # Default Course_Type for custom course categories (or if omitted)
    if (data.get("Course_Type") in (None, "")) and config.get("course_id"):
        data["Course_Type"] = config["course_id"]

    # Auto-apply tbl_Course_Fees based on intake dates when not overridden
    override_flag = str(data.get("Intake_Fees_Override") or "").strip().lower() in ("1", "true", "yes", "on")
    if not override_flag and data.get("Course_Type") not in (None, ""):
        try:
            cid = int(data["Course_Type"])
        except (TypeError, ValueError):
            cid = None
        if cid:
            matched_fee = lookup_course_fee_for_dates(cid, data.get("Start_Date"), data.get("End_Date"))
            if matched_fee:
                if data.get("Intake_Fees") in (None, ""):
                    data["Intake_Fees"] = matched_fee["CourseFee"]
                if data.get("Intake_Deposit") in (None, ""):
                    data["Intake_Deposit"] = matched_fee["DepositAmount"]

    fields = []
    values = []
    for k, v in data.items():
        if k in allowed and k in valid_cols:
            fields.append(f"[{k}]")
            values.append(None if v == "" else v)

    if not fields:
        raise HTTPException(status_code=400, detail="No valid fields provided")

    is_identity = _is_identity_col(intake_table, "IntakeID")
    if not is_identity:
        next_row = query_one(f"SELECT ISNULL(MAX(IntakeID), 0) + 1 AS next_id FROM [{intake_table}]")
        new_id = int(next_row["next_id"]) if next_row and next_row.get("next_id") is not None else 1
        fields.insert(0, "[IntakeID]")
        values.insert(0, new_id)
        placeholders = ", ".join(["?"] * len(fields))
        col_list = ", ".join(fields)
        sql = f"INSERT INTO [{intake_table}] ({col_list}) VALUES ({placeholders})"
        execute_non_query(sql, values)
    else:
        placeholders = ", ".join(["?"] * len(fields))
        col_list = ", ".join(fields)
        sql = f"INSERT INTO [{intake_table}] ({col_list}) OUTPUT INSERTED.IntakeID VALUES ({placeholders})"
        with get_db_cursor(commit=True) as cur:
            cur.execute(sql, values)
            row = cur.fetchone()
            new_id = row[0] if row else None

    return {"status": "created", "IntakeID": new_id}


@router.get("/{category}/{intake_id}")
def get_intake_detail(category: str, intake_id: int):
    cat_key, config = resolve_intake_category(category)
    intake_table = config["intake_table"]
    learner_table = config["learner_table"]
    assess_table = config["assessment_table"]
    invoice_type = config["invoice_type"]

    intake_sql = f"""
        SELECT
            i.*,
            f.First_Name + ' ' + ISNULL(f.Last_Name, '') as Facilitator_Name,
            a.First_Name + ' ' + ISNULL(a.Last_Name, '') as Assessor_Name,
            m.First_Name + ' ' + ISNULL(m.Last_Name, '') as Mentor_Name,
            md.First_Name + ' ' + ISNULL(md.Last_Name, '') as Moderator_Name,
            c.Course_Name
        FROM [{intake_table}] i
        LEFT JOIN tbl_Facilitators f ON i.Facilitator = f.ID
        LEFT JOIN tbl_Assessors a ON i.Assessor = a.ID
        LEFT JOIN tbl_Mentors m ON i.Mentor = m.ID
        LEFT JOIN tbl_Assessors md ON i.Moderator = md.ID
        LEFT JOIN tbl_Courses c ON i.Course_Type = c.CourseID
        WHERE i.IntakeID = ?
    """
    intake = query_one(intake_sql, [intake_id])
    if not intake:
        raise HTTPException(status_code=404, detail="Intake record not found")

    learners_sql = f"""
        SELECT
            il.*,
            l.Title as Learner_Title,
            l.First_Name,
            l.Last_Name as Learner_Last_Name,
            l.ID_Number,
            l.Cell,
            l.Learner_Email_Address,
            l.Status as Master_Learner_Status,
            lm.First_Name + ' ' + ISNULL(lm.Last_Name, '') as Mentor_Name
        FROM [{learner_table}] il
        LEFT JOIN tbl_Learners l ON il.LearnerID = l.LearnerID
        LEFT JOIN tbl_Mentors lm ON il.Mentor = lm.ID
        WHERE il.IntakeID = ?
        ORDER BY l.Last_Name ASC, l.First_Name ASC
    """
    learners = query_all(learners_sql, [intake_id])

    assessments_sql = f"""
        SELECT
            a.*,
            c.Course_Name
        FROM [{assess_table}] a
        LEFT JOIN tbl_Courses c ON a.Course = c.CourseID
        WHERE a.IntakeID = ?
        ORDER BY a.ModuleNo ASC, a.Cycle ASC, a.RegID ASC
    """
    assessments = query_all(assessments_sql, [intake_id])

    invoices_sql = """
        SELECT
            inv.InvoiceID, inv.ClientID, inv.Intake_Type, inv.IntakeID,
            inv.Payment_Option, inv.Inv_Total, inv.Payments_Rec, inv.Balance_OS, inv.Inv_Status,
            cl.Company_Name, cl.First_Name as Client_First_Name, cl.Last_Name as Client_Last_Name, cl.Client_Type
        FROM tbl_Invoicing inv
        LEFT JOIN tbl_Clients cl ON inv.ClientID = cl.ClientID
        WHERE inv.IntakeID = ? AND (inv.Intake_Type = ? OR inv.Intake_Type IS NULL)
        ORDER BY inv.InvoiceID DESC
    """
    invoices = query_all(invoices_sql, [intake_id, invoice_type])

    return {
        "category": cat_key,
        "categoryTitle": config["title"],
        "intake": intake,
        "learners": learners,
        "learnerCount": len(learners),
        "assessments": assessments,
        "invoices": invoices
    }


@router.put("/{category}/{intake_id}")
def update_intake(category: str, intake_id: int, payload: Dict[str, Any] = Body(...)):
    cat_key, config = resolve_intake_category(category)
    intake_table = config["intake_table"]
    allowed = COMMDEV_INTAKE_FIELDS if cat_key == "commdev" else STANDARD_INTAKE_FIELDS
    valid_cols = _get_table_columns(intake_table)

    sets = []
    values = []
    for k, v in payload.items():
        if k in allowed and k in valid_cols:
            sets.append(f"[{k}] = ?")
            values.append(None if v == "" else v)

    if not sets:
        raise HTTPException(status_code=400, detail="No valid fields to update")

    values.append(intake_id)
    sql = f"UPDATE [{intake_table}] SET {', '.join(sets)} WHERE IntakeID = ?"
    affected = execute_non_query(sql, values)
    if affected == 0:
        raise HTTPException(status_code=404, detail="Intake record not found")

    return {"status": "updated", "IntakeID": intake_id}


@router.post("/{category}/{intake_id}/learners")
def add_intake_learner(category: str, intake_id: int, payload: Dict[str, Any] = Body(...)):
    cat_key, config = resolve_intake_category(category)

    learner_id = payload.get("LearnerID")
    if not learner_id:
        raise HTTPException(status_code=400, detail="LearnerID is required")

    config = INTAKE_CATEGORY_MAP[cat_key]
    intake_table = config["intake_table"]
    learner_table = config["learner_table"]

    existing = query_one(f"SELECT ID FROM [{learner_table}] WHERE IntakeID = ? AND LearnerID = ?", [intake_id, learner_id])
    if existing:
        raise HTTPException(status_code=409, detail="Learner is already enrolled in this intake")

    learner = query_one("SELECT Last_Name FROM tbl_Learners WHERE LearnerID = ?", [learner_id])
    if not learner:
        raise HTTPException(status_code=404, detail="Learner not found")

    if not _is_identity_col(learner_table, "ID"):
        next_row = query_one(f"SELECT ISNULL(MAX(ID), 0) + 1 AS next_id FROM [{learner_table}]")
        new_row_id = int(next_row["next_id"]) if next_row and next_row.get("next_id") is not None else 1
        execute_non_query(
            f"""
            INSERT INTO [{learner_table}] (ID, IntakeID, LearnerID, Last_Name, Status, Payment_Option, Inactive)
            VALUES (?, ?, ?, ?, ?, ?, 0)
            """,
            [
                new_row_id,
                intake_id,
                learner_id,
                learner.get("Last_Name"),
                payload.get("Status") or "Active",
                payload.get("Payment_Option") or None,
            ],
        )
    else:
        sql = f"""
            INSERT INTO [{learner_table}] (IntakeID, LearnerID, Last_Name, Status, Payment_Option, Inactive)
            OUTPUT INSERTED.ID
            VALUES (?, ?, ?, ?, ?, 0)
        """
        with get_db_cursor(commit=True) as cur:
            cur.execute(sql, [
                intake_id,
                learner_id,
                learner.get("Last_Name"),
                payload.get("Status") or "Active",
                payload.get("Payment_Option") or None
            ])
            row = cur.fetchone()
            new_row_id = row[0] if row else None

    _refresh_intake_counts(intake_table, learner_table, intake_id)
    return {"status": "added", "ID": new_row_id}


@router.put("/{category}/{intake_id}/learners/{row_id}")
def update_intake_learner(category: str, intake_id: int, row_id: int, payload: Dict[str, Any] = Body(...)):
    cat_key, config = resolve_intake_category(category)
    intake_table = config["intake_table"]
    learner_table = config["learner_table"]
    valid_cols = _get_table_columns(learner_table)

    sets = []
    values = []
    for k, v in payload.items():
        if k in LEARNER_ALLOWED_FIELDS and k in valid_cols:
            sets.append(f"[{k}] = ?")
            values.append(None if v == "" else v)

    if not sets:
        raise HTTPException(status_code=400, detail="No valid fields to update")

    values.extend([row_id, intake_id])
    sql = f"UPDATE [{learner_table}] SET {', '.join(sets)} WHERE ID = ? AND IntakeID = ?"
    affected = execute_non_query(sql, values)
    if affected == 0:
        raise HTTPException(status_code=404, detail="Enrolled learner record not found")

    _refresh_intake_counts(intake_table, learner_table, intake_id)
    return {"status": "updated", "ID": row_id}


@router.delete("/{category}/{intake_id}/learners/{row_id}")
def remove_intake_learner(category: str, intake_id: int, row_id: int):
    cat_key, config = resolve_intake_category(category)
    intake_table = config["intake_table"]
    learner_table = config["learner_table"]

    affected = execute_non_query(
        f"DELETE FROM [{learner_table}] WHERE ID = ? AND IntakeID = ?",
        [row_id, intake_id]
    )
    if affected == 0:
        raise HTTPException(status_code=404, detail="Enrolled learner record not found")

    _refresh_intake_counts(intake_table, learner_table, intake_id)
    return {"status": "deleted", "ID": row_id}
