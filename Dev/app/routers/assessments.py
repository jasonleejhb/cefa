from fastapi import APIRouter, HTTPException, Query
from typing import Optional
from app.db import query_all, query_one

router = APIRouter(prefix="/api/assessments", tags=["assessments"])

ASSESSMENT_CATEGORY_MAP = {
    "saw": {
        "title": "Social Auxiliary Worker (SAW)",
        "table": "tbl_Reg_Theoretical_Assessments",
        "intake_table": "tbl_Intakes",
        "form_ref": "frm_Reg_Theory_Assess"
    },
    "sawnqf5": {
        "title": "SAW NQF5",
        "table": "tbl_Assessments_SAWNQF5",
        "intake_table": "tbl_Intakes_SAWNQF5",
        "form_ref": "frm_Assessments_SAWNQF5"
    },
    "cycw": {
        "title": "Child & Youth Care Work (CYCW)",
        "table": "tbl_Assessments_CYCW",
        "intake_table": "tbl_Intakes_CYCW",
        "form_ref": "frm_Assessments_CYCW"
    },
    "cycwnqf5": {
        "title": "CYCW NQF5",
        "table": "tbl_Assessments_CYCWNQF5",
        "intake_table": "tbl_Intakes_CYCWNQF5",
        "form_ref": "frm_Assessments_CYCWNQF5"
    },
    "commdev": {
        "title": "Community Development",
        "table": "tbl_Assessments_CommDev",
        "intake_table": "tbl_Intakes_CommDev",
        "form_ref": "frm_Assessments_CommDev"
    }
}


def resolve_assessment_category(category: str) -> tuple[str, dict]:
    cat_key = (category or "").lower().strip()
    if cat_key in ASSESSMENT_CATEGORY_MAP:
        cfg = dict(ASSESSMENT_CATEGORY_MAP[cat_key])
        cfg["is_custom"] = False
        cfg["course_id"] = None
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
            "table": "tbl_Assessments_Custom",
            "intake_table": "tbl_Intakes_Custom",
            "form_ref": "frm_Reg_Theory_Assess",
            "is_custom": True,
            "course_id": course_id,
        }

    raise HTTPException(status_code=400, detail=f"Invalid category '{category}'.")

@router.get("")
def list_assessments(
    category: str = Query("saw", description="Category key: saw, sawnqf5, cycw, cycwnqf5, commdev"),
    search: Optional[str] = Query(None, description="Search query"),
    status: Optional[str] = Query(None, description="Status filter"),
    sort: Optional[str] = Query("RegID", description="Column to sort by"),
    order: Optional[str] = Query("desc", description="Sort order: asc or desc"),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200)
):
    cat_key, config = resolve_assessment_category(category)
    table = config["table"]
    intake_table = config["intake_table"]

    allowed_sorts = {
        "regid": "a.RegID",
        "intakeid": "a.IntakeID",
        "moduleno": "a.ModuleNo",
        "cycle": "a.Cycle",
        "status": "a.Status",
        "competent_1": "a.Competent_1",
        "not_yet_competent_1": "a.Not_Yet_Competent_1",
        "marking_complete_1": "a.Marking_Complete_1"
    }
    
    sort_column = allowed_sorts.get(sort.lower(), "a.RegID")
    sort_direction = "DESC" if order.lower() == "desc" else "ASC"

    where_clauses = ["1=1"]
    params = []

    if config.get("is_custom"):
        where_clauses.append("a.Course = ?")
        params.append(config["course_id"])

    if status and status.lower() != "all":
        where_clauses.append("LOWER(LTRIM(RTRIM(a.Status))) = ?")
        params.append(status.lower().strip())

    if search:
        search_pattern = f"%{search.strip()}%"
        where_clauses.append("(CAST(a.RegID as nvarchar) LIKE ? OR CAST(a.IntakeID as nvarchar) LIKE ? OR CAST(a.ModuleNo as nvarchar) LIKE ? OR a.Status LIKE ?)")
        params.extend([search_pattern, search_pattern, search_pattern, search_pattern])

    where_str = " AND ".join(where_clauses)
    offset = (page - 1) * limit

    count_sql = f"SELECT COUNT(*) FROM [{table}] a WHERE {where_str}"
    count_res = query_one(count_sql, params)
    total_count = list(count_res.values())[0] if count_res else 0

    intake_name_expr = "itk.Intake_Description" if cat_key == "commdev" else "itk.Intake_Name"

    data_sql = f"""
        SELECT 
            a.*,
            {intake_name_expr} as Intake_Name,
            c.Course_Name,
            f.First_Name + ' ' + ISNULL(f.Last_Name, '') as Facilitator_Name,
            ass.First_Name + ' ' + ISNULL(ass.Last_Name, '') as Assessor_Name,
            m.First_Name + ' ' + ISNULL(m.Last_Name, '') as Mentor_Name
        FROM [{table}] a
        LEFT JOIN [{intake_table}] itk ON a.IntakeID = itk.IntakeID
        LEFT JOIN tbl_Courses c ON a.Course = c.CourseID
        LEFT JOIN tbl_Facilitators f ON a.Facilitator = f.ID
        LEFT JOIN tbl_Assessors ass ON a.Assessor = ass.ID
        LEFT JOIN tbl_Mentors m ON a.Mentor = m.ID
        WHERE {where_str}
        ORDER BY {sort_column} {sort_direction}
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """
    
    query_params = params + [offset, limit]
    rows = query_all(data_sql, query_params)

    return {
        "category": cat_key,
        "categoryTitle": config["title"],
        "formRef": config["form_ref"],
        "tableName": table,
        "page": page,
        "limit": limit,
        "total": total_count,
        "items": rows
    }

@router.get("/{category}/{reg_id}")
def get_assessment_detail(category: str, reg_id: int):
    cat_key, config = resolve_assessment_category(category)
    table = config["table"]
    intake_table = config["intake_table"]

    intake_name_expr = "itk.Intake_Description" if cat_key == "commdev" else "itk.Intake_Name"

    sql = f"""
        SELECT 
            a.*,
            {intake_name_expr} as Intake_Name,
            c.Course_Name,
            f.First_Name + ' ' + ISNULL(f.Last_Name, '') as Facilitator_Name,
            ass.First_Name + ' ' + ISNULL(ass.Last_Name, '') as Assessor_Name,
            m.First_Name + ' ' + ISNULL(m.Last_Name, '') as Mentor_Name
        FROM [{table}] a
        LEFT JOIN [{intake_table}] itk ON a.IntakeID = itk.IntakeID
        LEFT JOIN tbl_Courses c ON a.Course = c.CourseID
        LEFT JOIN tbl_Facilitators f ON a.Facilitator = f.ID
        LEFT JOIN tbl_Assessors ass ON a.Assessor = ass.ID
        LEFT JOIN tbl_Mentors m ON a.Mentor = m.ID
        WHERE a.RegID = ?
    """
    assessment = query_one(sql, [reg_id])
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment record not found")

    return {
        "category": cat_key,
        "categoryTitle": config["title"],
        "formRef": config["form_ref"],
        "assessment": assessment
    }
