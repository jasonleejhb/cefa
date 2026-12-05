from datetime import date
import re
from typing import Any, Dict, Optional
from fastapi import APIRouter, Body, HTTPException, Query
from app.db import execute_non_query, get_db_cursor, query_all, query_one

router = APIRouter(prefix="/api/courses", tags=["courses"])

# Legacy CourseIDs that already have dedicated built-in sidebar items
BUILTIN_COURSE_IDS = {1, 4, 7, 8, 9}
BUILTIN_COURSE_TO_INVOICE_TYPE = {
    1: "Social Auxiliary",
    4: "Community Development",
    7: "Child and Youth Care Work",
    8: "SAW NQF5",
    9: "CYCW NQF5",
}


def _next_int_id(table_name: str, id_col: str) -> int:
    row = query_one(f"SELECT ISNULL(MAX([{id_col}]), 0) + 1 AS next_id FROM [{table_name}]")
    return int(row["next_id"]) if row and row.get("next_id") is not None else 1


def _parse_date(val: Any) -> Optional[str]:
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    s = s[:10]
    try:
        date.fromisoformat(s)
        return s
    except ValueError:
        return None


def _parse_float(val: Any) -> Optional[float]:
    if val is None or str(val).strip() == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _parse_int(val: Any) -> Optional[int]:
    if val is None or str(val).strip() == "":
        return None
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return None


def _extract_module_number(module_name: Optional[str], fallback_id: Optional[int] = None) -> Optional[int]:
    if module_name:
        m = re.search(r"(\d+)", str(module_name))
        if m:
            return int(m.group(1))
    return fallback_id


def _get_course_related_counts(course_id: int, course_name: str) -> dict:
    """Count intakes, assessments, and invoices related to a course."""
    intake_tables = [
        "tbl_Intakes",
        "tbl_Intakes_SAWNQF5",
        "tbl_Intakes_CYCW",
        "tbl_Intakes_CYCWNQF5",
        "tbl_Intakes_CommDev",
        "tbl_Intakes_Custom",
    ]
    intake_count = 0
    for tbl in intake_tables:
        row = query_one(f"SELECT COUNT(*) AS cnt FROM dbo.[{tbl}] WHERE Course_Type = ?", [course_id])
        intake_count += int(row["cnt"]) if row else 0

    builtin_intake_map = {
        1: "tbl_Intakes",
        4: "tbl_Intakes_CommDev",
        7: "tbl_Intakes_CYCW",
        8: "tbl_Intakes_SAWNQF5",
        9: "tbl_Intakes_CYCWNQF5",
    }
    if course_id in builtin_intake_map and intake_count == 0:
        row = query_one(f"SELECT COUNT(*) AS cnt FROM dbo.[{builtin_intake_map[course_id]}]")
        intake_count += int(row["cnt"]) if row else 0

    assess_tables = [
        "tbl_Reg_Theoretical_Assessments",
        "tbl_Assessments_SAWNQF5",
        "tbl_Assessments_CYCW",
        "tbl_Assessments_CYCWNQF5",
        "tbl_Assessments_CommDev",
        "tbl_Assessments_Custom",
    ]
    assess_count = 0
    for tbl in assess_tables:
        row = query_one(f"SELECT COUNT(*) AS cnt FROM dbo.[{tbl}] WHERE Course = ?", [course_id])
        assess_count += int(row["cnt"]) if row else 0

    inv_types = [course_name]
    if course_id in BUILTIN_COURSE_TO_INVOICE_TYPE:
        inv_types.append(BUILTIN_COURSE_TO_INVOICE_TYPE[course_id])
    inv_types = [t for t in inv_types if t]

    invoice_count = 0
    if inv_types:
        placeholders = ", ".join(["LOWER(?)"] * len(inv_types))
        row = query_one(
            f"SELECT COUNT(*) AS cnt FROM dbo.tbl_Invoicing WHERE LOWER(LTRIM(RTRIM(ISNULL(Intake_Type, '')))) IN ({placeholders})",
            inv_types,
        )
        invoice_count += int(row["cnt"]) if row else 0

    reasons = []
    if intake_count > 0:
        reasons.append(f"{intake_count} intake(s)")
    if assess_count > 0:
        reasons.append(f"{assess_count} assessment(s)")
    if invoice_count > 0:
        reasons.append(f"{invoice_count} invoice(s)")

    return {
        "intakes": intake_count,
        "assessments": assess_count,
        "invoices": invoice_count,
        "hasRelated": (intake_count + assess_count + invoice_count) > 0,
        "reasonText": ", ".join(reasons),
    }


def lookup_course_fee_for_dates(course_id: int, start_date: Any, end_date: Any = None) -> Optional[dict]:
    """Find matching Course Fees entry for a course based on intake Start_Date (or End_Date)."""
    ref_date = _parse_date(start_date) or _parse_date(end_date)
    if not course_id or not ref_date:
        return None
    return query_one(
        """
        SELECT TOP 1 ID, CourseID, FromDate, ToDate, CourseFee, DepositAmount
        FROM dbo.tbl_Course_Fees
        WHERE CourseID = ? AND ? BETWEEN FromDate AND ToDate
        ORDER BY FromDate DESC, ID DESC
        """,
        [course_id, ref_date],
    )


@router.get("")
def list_courses(search: Optional[str] = Query(None)):
    """List all courses with module, assessment, fee counts, and delete eligibility."""
    where_sql = "WHERE 1=1"
    params = []
    if search and search.strip():
        where_sql += " AND (c.Course_Name LIKE ? OR c.Comments LIKE ?)"
        pat = f"%{search.strip()}%"
        params.extend([pat, pat])

    sql = f"""
        SELECT
            c.CourseID,
            c.Course_Name,
            c.[Course_Length(months)] AS Course_Length,
            c.Modules,
            c.Cycles,
            c.Comments,
            ISNULL(c.Show_In_Menu, 0) AS Show_In_Menu,
            (SELECT COUNT(*) FROM dbo.tbl_Course_Modules m WHERE m.CourseID = c.CourseID) AS ModuleCount,
            (SELECT COUNT(*) FROM dbo.tbl_Course_Assessments a WHERE a.CourseID = c.CourseID) AS AssessmentCount,
            (SELECT COUNT(*) FROM dbo.tbl_Course_Fees f WHERE f.CourseID = c.CourseID) AS FeeCount
        FROM dbo.tbl_Courses c
        {where_sql}
        ORDER BY c.CourseID ASC
    """
    items = query_all(sql, params)
    for item in items:
        cid = item["CourseID"]
        rel = _get_course_related_counts(cid, (item.get("Course_Name") or "").strip())
        item["isBuiltIn"] = cid in BUILTIN_COURSE_IDS
        item["categoryKey"] = None if cid in BUILTIN_COURSE_IDS else (f"course_{cid}" if item.get("Show_In_Menu") else None)
        item["related"] = rel
    return {"items": items}


@router.post("")
def create_course(payload: Dict[str, Any] = Body(...)):
    """Create a new course and enable it under Intakes & Assessments."""
    name = str(payload.get("Course_Name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Course Name is required.")

    dup = query_one(
        "SELECT CourseID FROM dbo.tbl_Courses WHERE LOWER(LTRIM(RTRIM(Course_Name))) = LOWER(?)",
        [name],
    )
    if dup:
        raise HTTPException(status_code=409, detail=f"A course named '{name}' already exists.")

    new_id = _next_int_id("tbl_Courses", "CourseID")
    course_length = _parse_int(payload.get("Course_Length"))
    modules = _parse_int(payload.get("Modules"))
    cycles = _parse_int(payload.get("Cycles"))
    comments = (payload.get("Comments") or "").strip() or None
    show_in_menu = 1 if payload.get("Show_In_Menu", True) else 0

    execute_non_query(
        """
        INSERT INTO dbo.tbl_Courses (CourseID, Course_Name, [Course_Length(months)], Modules, Cycles, Comments, Show_In_Menu)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [new_id, name, course_length, modules, cycles, comments, show_in_menu],
    )

    return {
        "status": "created",
        "CourseID": new_id,
        "Course_Name": name,
        "categoryKey": f"course_{new_id}" if show_in_menu else None,
    }


@router.get("/{course_id}")
def get_course_detail(course_id: int):
    """Get course details along with Modules, Assessments, Course Fees, and related-record flags."""
    course = query_one(
        """
        SELECT
            CourseID,
            Course_Name,
            [Course_Length(months)] AS Course_Length,
            Modules,
            Cycles,
            Comments,
            ISNULL(Show_In_Menu, 0) AS Show_In_Menu
        FROM dbo.tbl_Courses
        WHERE CourseID = ?
        """,
        [course_id],
    )
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")

    modules = query_all(
        "SELECT ID, CourseID, Module_Name, Description, Cycle, Credits FROM dbo.tbl_Course_Modules WHERE CourseID = ? ORDER BY Cycle ASC, ID ASC",
        [course_id],
    )
    assessments = query_all(
        "SELECT ID, CourseID, Module, Description FROM dbo.tbl_Course_Assessments WHERE CourseID = ? ORDER BY Module ASC, ID ASC",
        [course_id],
    )
    fees = query_all(
        "SELECT ID, CourseID, FromDate, ToDate, CourseFee, DepositAmount FROM dbo.tbl_Course_Fees WHERE CourseID = ? ORDER BY FromDate ASC, ID ASC",
        [course_id],
    )
    related = _get_course_related_counts(course_id, (course.get("Course_Name") or "").strip())

    # Precompute linked counts so UI can warn immediately without a confirmation dialog
    mod_assess_counts = {}
    for a in assessments:
        m_no = a.get("Module")
        if m_no is not None:
            mod_assess_counts[m_no] = mod_assess_counts.get(m_no, 0) + 1
    for m in modules:
        m_num = _extract_module_number(m.get("Module_Name"), m.get("ID"))
        m["linkedCount"] = mod_assess_counts.get(m_num, 0)

    assess_tables = [
        "tbl_Reg_Theoretical_Assessments",
        "tbl_Assessments_SAWNQF5",
        "tbl_Assessments_CYCW",
        "tbl_Assessments_CYCWNQF5",
        "tbl_Assessments_CommDev",
        "tbl_Assessments_Custom",
    ]
    assess_usage = {}
    for tbl in assess_tables:
        has_type = query_one(
            "SELECT 1 AS ok FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = ? AND COLUMN_NAME = 'Assessment_Type'",
            [tbl],
        )
        if has_type:
            rows = query_all(
                f"SELECT Assessment_Type, COUNT(*) AS cnt FROM dbo.[{tbl}] WHERE Course = ? AND Assessment_Type IS NOT NULL GROUP BY Assessment_Type",
                [course_id],
            )
            for r in rows:
                at = r.get("Assessment_Type")
                assess_usage[at] = assess_usage.get(at, 0) + int(r.get("cnt") or 0)
    for a in assessments:
        a["linkedCount"] = assess_usage.get(a["ID"], 0)

    return {
        "course": course,
        "modules": modules,
        "assessments": assessments,
        "fees": fees,
        "isBuiltIn": course_id in BUILTIN_COURSE_IDS,
        "related": related,
    }


@router.put("/{course_id}")
def update_course(course_id: int, payload: Dict[str, Any] = Body(...)):
    """Update course header fields (requires at least one Course Fee and locks Course_Name if related records exist)."""
    existing = query_one("SELECT CourseID, Course_Name FROM dbo.tbl_Courses WHERE CourseID = ?", [course_id])
    if not existing:
        raise HTTPException(status_code=404, detail="Course not found.")

    fee_row = query_one("SELECT COUNT(*) AS cnt FROM dbo.tbl_Course_Fees WHERE CourseID = ?", [course_id])
    if not fee_row or int(fee_row["cnt"]) == 0:
        raise HTTPException(
            status_code=400,
            detail="Cannot save course: please capture at least one Course Fee first.",
        )

    old_name = (existing["Course_Name"] or "").strip()
    name = str(payload.get("Course_Name") if "Course_Name" in payload else old_name).strip()
    if not name:
        raise HTTPException(status_code=400, detail="Course Name is required.")

    if name.lower() != old_name.lower():
        rel = _get_course_related_counts(course_id, old_name)
        if rel["hasRelated"]:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot rename '{old_name}' because related records exist: {rel['reasonText']}.",
            )

    dup = query_one(
        "SELECT CourseID FROM dbo.tbl_Courses WHERE LOWER(LTRIM(RTRIM(Course_Name))) = LOWER(?) AND CourseID <> ?",
        [name, course_id],
    )
    if dup:
        raise HTTPException(status_code=409, detail=f"Another course named '{name}' already exists.")

    course_length = _parse_int(payload.get("Course_Length"))
    modules = _parse_int(payload.get("Modules"))
    cycles = _parse_int(payload.get("Cycles"))
    comments = (payload.get("Comments") or "").strip() or None
    show_in_menu = 1 if payload.get("Show_In_Menu", True) else 0

    execute_non_query(
        """
        UPDATE dbo.tbl_Courses
        SET Course_Name = ?, [Course_Length(months)] = ?, Modules = ?, Cycles = ?, Comments = ?, Show_In_Menu = ?
        WHERE CourseID = ?
        """,
        [name, course_length, modules, cycles, comments, show_in_menu, course_id],
    )
    return {"status": "updated", "CourseID": course_id}


@router.delete("/{course_id}")
def delete_course(course_id: int):
    """Delete a course only if no related intakes, assessments, or invoices exist."""
    course = query_one("SELECT CourseID, Course_Name FROM dbo.tbl_Courses WHERE CourseID = ?", [course_id])
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")

    course_name = (course.get("Course_Name") or "").strip()
    rel = _get_course_related_counts(course_id, course_name)

    if rel["hasRelated"]:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot delete '{course_name}' because related records exist: {rel['reasonText']}.",
        )

    with get_db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM dbo.tbl_Course_Fees WHERE CourseID = ?", [course_id])
        cur.execute("DELETE FROM dbo.tbl_Course_Modules WHERE CourseID = ?", [course_id])
        cur.execute("DELETE FROM dbo.tbl_Course_Assessments WHERE CourseID = ?", [course_id])
        cur.execute("DELETE FROM dbo.tbl_Courses WHERE CourseID = ?", [course_id])

    return {"status": "deleted", "CourseID": course_id}


# ---------------------------------------------------------------------------
# Subform 1: Course Modules
# ---------------------------------------------------------------------------
@router.post("/{course_id}/modules")
def add_course_module(course_id: int, payload: Dict[str, Any] = Body(...)):
    mod_name = str(payload.get("Module_Name") or "").strip()
    if not mod_name:
        raise HTTPException(status_code=400, detail="Module Name is required.")
    new_id = _next_int_id("tbl_Course_Modules", "ID")
    execute_non_query(
        """
        INSERT INTO dbo.tbl_Course_Modules (ID, CourseID, Module_Name, Description, Cycle, Credits)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        [
            new_id,
            course_id,
            mod_name,
            (payload.get("Description") or "").strip() or None,
            _parse_int(payload.get("Cycle")),
            _parse_float(payload.get("Credits")),
        ],
    )
    return {"status": "created", "ID": new_id}


@router.put("/{course_id}/modules/{row_id}")
def update_course_module(course_id: int, row_id: int, payload: Dict[str, Any] = Body(...)):
    mod_name = str(payload.get("Module_Name") or "").strip()
    if not mod_name:
        raise HTTPException(status_code=400, detail="Module Name is required.")
    affected = execute_non_query(
        """
        UPDATE dbo.tbl_Course_Modules
        SET Module_Name = ?, Description = ?, Cycle = ?, Credits = ?
        WHERE ID = ? AND CourseID = ?
        """,
        [
            mod_name,
            (payload.get("Description") or "").strip() or None,
            _parse_int(payload.get("Cycle")),
            _parse_float(payload.get("Credits")),
            row_id,
            course_id,
        ],
    )
    if affected == 0:
        raise HTTPException(status_code=404, detail="Module not found.")
    return {"status": "updated", "ID": row_id}


@router.delete("/{course_id}/modules/{row_id}")
def delete_course_module(course_id: int, row_id: int):
    mod = query_one(
        "SELECT ID, Module_Name FROM dbo.tbl_Course_Modules WHERE ID = ? AND CourseID = ?",
        [row_id, course_id],
    )
    if not mod:
        raise HTTPException(status_code=404, detail="Module not found.")

    mod_num = _extract_module_number(mod.get("Module_Name"), row_id)
    linked = query_one(
        "SELECT COUNT(*) AS cnt FROM dbo.tbl_Course_Assessments WHERE CourseID = ? AND Module = ?",
        [course_id, mod_num],
    )
    if linked and int(linked["cnt"]) > 0:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot delete '{mod.get('Module_Name')}' because it is linked to {linked['cnt']} course assessment(s).",
        )

    execute_non_query(
        "DELETE FROM dbo.tbl_Course_Modules WHERE ID = ? AND CourseID = ?",
        [row_id, course_id],
    )
    return {"status": "deleted", "ID": row_id}


# ---------------------------------------------------------------------------
# Subform 2: Course Assessments
# ---------------------------------------------------------------------------
@router.post("/{course_id}/assessments")
def add_course_assessment(course_id: int, payload: Dict[str, Any] = Body(...)):
    desc = str(payload.get("Description") or "").strip()
    mod_no = _parse_int(payload.get("Module"))
    if not desc:
        raise HTTPException(status_code=400, detail="Assessment Description is required.")
    new_id = _next_int_id("tbl_Course_Assessments", "ID")
    execute_non_query(
        """
        INSERT INTO dbo.tbl_Course_Assessments (ID, CourseID, Module, Description)
        VALUES (?, ?, ?, ?)
        """,
        [new_id, course_id, mod_no, desc],
    )
    return {"status": "created", "ID": new_id}


@router.post("/{course_id}/assessments/copy-from-modules")
def copy_modules_to_assessments(course_id: int):
    """Add all modules from Course Modules into Course Assessments."""
    modules = query_all(
        "SELECT ID, Module_Name, Description FROM dbo.tbl_Course_Modules WHERE CourseID = ? ORDER BY Cycle ASC, ID ASC",
        [course_id],
    )
    if not modules:
        raise HTTPException(status_code=400, detail="No modules exist for this course yet.")

    added = 0
    for idx, m in enumerate(modules, start=1):
        mod_num = _extract_module_number(m.get("Module_Name"), idx)
        desc = (m.get("Description") or m.get("Module_Name") or f"Module {mod_num}").strip()
        exists = query_one(
            "SELECT ID FROM dbo.tbl_Course_Assessments WHERE CourseID = ? AND Module = ? AND LOWER(LTRIM(RTRIM(Description))) = LOWER(?)",
            [course_id, mod_num, desc],
        )
        if not exists:
            new_id = _next_int_id("tbl_Course_Assessments", "ID")
            execute_non_query(
                "INSERT INTO dbo.tbl_Course_Assessments (ID, CourseID, Module, Description) VALUES (?, ?, ?, ?)",
                [new_id, course_id, mod_num, desc],
            )
            added += 1

    return {"status": "ok", "added": added}


@router.put("/{course_id}/assessments/{row_id}")
def update_course_assessment(course_id: int, row_id: int, payload: Dict[str, Any] = Body(...)):
    desc = str(payload.get("Description") or "").strip()
    mod_no = _parse_int(payload.get("Module"))
    if not desc:
        raise HTTPException(status_code=400, detail="Assessment Description is required.")
    affected = execute_non_query(
        """
        UPDATE dbo.tbl_Course_Assessments
        SET Module = ?, Description = ?
        WHERE ID = ? AND CourseID = ?
        """,
        [mod_no, desc, row_id, course_id],
    )
    if affected == 0:
        raise HTTPException(status_code=404, detail="Course assessment not found.")
    return {"status": "updated", "ID": row_id}


@router.delete("/{course_id}/assessments/{row_id}")
def delete_course_assessment(course_id: int, row_id: int):
    assess_row = query_one(
        "SELECT ID, Module, Description FROM dbo.tbl_Course_Assessments WHERE ID = ? AND CourseID = ?",
        [row_id, course_id],
    )
    if not assess_row:
        raise HTTPException(status_code=404, detail="Course assessment not found.")

    assess_tables = [
        "tbl_Reg_Theoretical_Assessments",
        "tbl_Assessments_SAWNQF5",
        "tbl_Assessments_CYCW",
        "tbl_Assessments_CYCWNQF5",
        "tbl_Assessments_CommDev",
        "tbl_Assessments_Custom",
    ]
    linked_count = 0
    for tbl in assess_tables:
        has_type = query_one(
            "SELECT 1 AS ok FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = ? AND COLUMN_NAME = 'Assessment_Type'",
            [tbl],
        )
        if has_type:
            cnt_row = query_one(
                f"SELECT COUNT(*) AS cnt FROM dbo.[{tbl}] WHERE Course = ? AND Assessment_Type = ?",
                [course_id, row_id],
            )
            linked_count += int(cnt_row["cnt"]) if cnt_row else 0

    if linked_count > 0:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot delete '{assess_row.get('Description')}' because it is linked to {linked_count} existing assessment record(s).",
        )

    execute_non_query(
        "DELETE FROM dbo.tbl_Course_Assessments WHERE ID = ? AND CourseID = ?",
        [row_id, course_id],
    )
    return {"status": "deleted", "ID": row_id}


# ---------------------------------------------------------------------------
# Subform 3: Course Fees (All fields mandatory)
# ---------------------------------------------------------------------------
def _validate_fee_payload(payload: Dict[str, Any]):
    from_date = _parse_date(payload.get("FromDate"))
    to_date = _parse_date(payload.get("ToDate"))
    course_fee = _parse_float(payload.get("CourseFee"))
    deposit_amount = _parse_float(payload.get("DepositAmount"))

    if not from_date or not to_date or course_fee is None or deposit_amount is None:
        raise HTTPException(
            status_code=400,
            detail="All fee fields (FromDate, ToDate, CourseFee, DepositAmount) are mandatory.",
        )
    if from_date > to_date:
        raise HTTPException(status_code=400, detail="FromDate cannot be after ToDate.")
    if course_fee < 0 or deposit_amount < 0:
        raise HTTPException(status_code=400, detail="CourseFee and DepositAmount must be non-negative.")

    return from_date, to_date, course_fee, deposit_amount


@router.post("/{course_id}/fees")
def add_course_fee(course_id: int, payload: Dict[str, Any] = Body(...)):
    if not query_one("SELECT CourseID FROM dbo.tbl_Courses WHERE CourseID = ?", [course_id]):
        raise HTTPException(status_code=404, detail="Course not found.")
    from_date, to_date, course_fee, deposit_amount = _validate_fee_payload(payload)

    with get_db_cursor(commit=True) as cur:
        cur.execute(
            """
            INSERT INTO dbo.tbl_Course_Fees (CourseID, FromDate, ToDate, CourseFee, DepositAmount)
            OUTPUT INSERTED.ID
            VALUES (?, ?, ?, ?, ?)
            """,
            [course_id, from_date, to_date, course_fee, deposit_amount],
        )
        row = cur.fetchone()
        new_id = row[0] if row else None

    return {"status": "created", "ID": new_id}


@router.put("/{course_id}/fees/{fee_id}")
def update_course_fee(course_id: int, fee_id: int, payload: Dict[str, Any] = Body(...)):
    from_date, to_date, course_fee, deposit_amount = _validate_fee_payload(payload)
    affected = execute_non_query(
        """
        UPDATE dbo.tbl_Course_Fees
        SET FromDate = ?, ToDate = ?, CourseFee = ?, DepositAmount = ?
        WHERE ID = ? AND CourseID = ?
        """,
        [from_date, to_date, course_fee, deposit_amount, fee_id, course_id],
    )
    if affected == 0:
        raise HTTPException(status_code=404, detail="Course fee entry not found.")
    return {"status": "updated", "ID": fee_id}


@router.delete("/{course_id}/fees/{fee_id}")
def delete_course_fee(course_id: int, fee_id: int):
    affected = execute_non_query(
        "DELETE FROM dbo.tbl_Course_Fees WHERE ID = ? AND CourseID = ?",
        [fee_id, course_id],
    )
    if affected == 0:
        raise HTTPException(status_code=404, detail="Course fee entry not found.")
    return {"status": "deleted", "ID": fee_id}


@router.get("/{course_id}/fee-for-date")
def get_course_fee_for_date(
    course_id: int,
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
):
    fee = lookup_course_fee_for_dates(course_id, start_date, end_date)
    return {"found": bool(fee), "fee": fee}
