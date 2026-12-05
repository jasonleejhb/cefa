from fastapi import APIRouter, HTTPException, Query
from typing import Optional
from app.db import query_all, query_one

router = APIRouter(prefix="/api/intakes", tags=["intakes"])

INTAKE_CATEGORY_MAP = {
    "saw": {
        "title": "Social Auxiliary Worker (SAW)",
        "intake_table": "tbl_Intakes",
        "learner_table": "tbl_Intakes_Learners",
        "form_ref": "frm_Intakes"
    },
    "sawnqf5": {
        "title": "SAW NQF5",
        "intake_table": "tbl_Intakes_SAWNQF5",
        "learner_table": "tbl_Intakes_Learners_SAWNQF5",
        "form_ref": "frm_Intakes_SAWNQF5"
    },
    "cycw": {
        "title": "Child & Youth Care Work (CYCW)",
        "intake_table": "tbl_Intakes_CYCW",
        "learner_table": "tbl_Intakes_Learners_CYCW",
        "form_ref": "frm_Intakes_CYCW"
    },
    "cycwnqf5": {
        "title": "CYCW NQF5",
        "intake_table": "tbl_Intakes_CYCWNQF5",
        "learner_table": "tbl_Intakes_Learners_CYCWNQF5",
        "form_ref": "frm_Intakes_CYCWNQF5"
    },
    "commdev": {
        "title": "Community Development",
        "intake_table": "tbl_Intakes_CommDev",
        "learner_table": "tbl_Intakes_Learners_CommDev",
        "form_ref": "frm_Intakes_CommDev"
    }
}

@router.get("")
def list_intakes(
    category: str = Query("saw", description="Category key: saw, sawnqf5, cycw, cycwnqf5, commdev"),
    search: Optional[str] = Query(None, description="Search query"),
    status: Optional[str] = Query(None, description="Status filter"),
    sort: Optional[str] = Query("IntakeID", description="Column to sort by"),
    order: Optional[str] = Query("desc", description="Sort order: asc or desc"),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200)
):
    cat_key = category.lower().strip()
    if cat_key not in INTAKE_CATEGORY_MAP:
        raise HTTPException(status_code=400, detail=f"Invalid category '{category}'. Available: {list(INTAKE_CATEGORY_MAP.keys())}")
    
    config = INTAKE_CATEGORY_MAP[cat_key]
    table = config["intake_table"]

    allowed_sorts = {
        "intakeid": "i.IntakeID",
        "intake_name": "i.Intake_Name",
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

    name_col = "i.Intake_Description" if cat_key == "commdev" else "i.Intake_Name"

    where_clauses = ["1=1"]
    params = []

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
        "formRef": config["form_ref"],
        "tableName": table,
        "page": page,
        "limit": limit,
        "total": total_count,
        "items": rows
    }

@router.get("/{category}/{intake_id}")
def get_intake_detail(category: str, intake_id: int):
    cat_key = category.lower().strip()
    if cat_key not in INTAKE_CATEGORY_MAP:
        raise HTTPException(status_code=400, detail="Invalid category")
    
    config = INTAKE_CATEGORY_MAP[cat_key]
    intake_table = config["intake_table"]
    learner_table = config["learner_table"]

    intake_sql = f"""
        SELECT 
            i.*,
            f.First_Name + ' ' + ISNULL(f.Last_Name, '') as Facilitator_Name,
            a.First_Name + ' ' + ISNULL(a.Last_Name, '') as Assessor_Name,
            m.First_Name + ' ' + ISNULL(m.Last_Name, '') as Mentor_Name
        FROM [{intake_table}] i
        LEFT JOIN tbl_Facilitators f ON i.Facilitator = f.ID
        LEFT JOIN tbl_Assessors a ON i.Assessor = a.ID
        LEFT JOIN tbl_Mentors m ON i.Mentor = m.ID
        WHERE i.IntakeID = ?
    """
    intake = query_one(intake_sql, [intake_id])
    if not intake:
        raise HTTPException(status_code=404, detail="Intake record not found")

    learners_sql = f"""
        SELECT 
            il.*,
            l.First_Name,
            l.Last_Name,
            l.ID_Number,
            l.Cell,
            l.Learner_Email_Address,
            l.Status as Learner_Status
        FROM [{learner_table}] il
        LEFT JOIN tbl_Learners l ON il.LearnerID = l.LearnerID
        WHERE il.IntakeID = ?
        ORDER BY l.Last_Name ASC, l.First_Name ASC
    """
    learners = query_all(learners_sql, [intake_id])

    return {
        "category": cat_key,
        "categoryTitle": config["title"],
        "formRef": config["form_ref"],
        "intake": intake,
        "learners": learners,
        "learnerCount": len(learners)
    }
