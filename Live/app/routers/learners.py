from fastapi import APIRouter, HTTPException, Query
from typing import Optional
from app.db import query_all, query_one

router = APIRouter(prefix="/api/learners", tags=["learners"])

@router.get("")
def list_learners(
    search: Optional[str] = Query(None, description="Search by Name, ID Number, Cell, Email"),
    status: Optional[str] = Query(None, description="Status filter: Active, Inactive, etc."),
    province: Optional[str] = Query(None, description="Province filter"),
    sort: Optional[str] = Query("LearnerID", description="Sort column"),
    order: Optional[str] = Query("desc", description="Sort order: asc or desc"),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200)
):
    allowed_sorts = {
        "learnerid": "l.LearnerID",
        "first_name": "l.First_Name",
        "last_name": "l.Last_Name",
        "id_number": "l.ID_Number",
        "gender": "l.Gender",
        "province_res": "l.Province_Res",
        "status": "l.Status",
        "date_registered": "l.Date_Registered",
        "cell": "l.Cell"
    }
    
    sort_column = allowed_sorts.get(sort.lower(), "l.LearnerID")
    sort_direction = "DESC" if order.lower() == "desc" else "ASC"

    where_clauses = ["1=1"]
    params = []

    if status and status.lower() != "all":
        where_clauses.append("LOWER(LTRIM(RTRIM(l.Status))) = ?")
        params.append(status.lower().strip())

    if province and province.lower() != "all":
        where_clauses.append("LOWER(LTRIM(RTRIM(l.Province_Res))) LIKE ?")
        params.append(f"%{province.lower().strip()}%")

    if search:
        search_pattern = f"%{search.strip()}%"
        where_clauses.append("""
            (l.First_Name LIKE ? 
             OR l.Last_Name LIKE ? 
             OR l.ID_Number LIKE ? 
             OR l.Cell LIKE ? 
             OR l.Learner_Email_Address LIKE ? 
             OR CAST(l.LearnerID as nvarchar) LIKE ?)
        """)
        params.extend([search_pattern, search_pattern, search_pattern, search_pattern, search_pattern, search_pattern])

    where_str = " AND ".join(where_clauses)
    offset = (page - 1) * limit

    count_sql = f"SELECT COUNT(*) FROM tbl_Learners l WHERE {where_str}"
    count_res = query_one(count_sql, params)
    total_count = list(count_res.values())[0] if count_res else 0

    data_sql = f"""
        SELECT 
            l.LearnerID,
            l.Old_Student_Number,
            l.Title,
            l.Learner_Initials,
            l.First_Name,
            l.Last_Name,
            l.Date_Registered,
            l.ID_Number,
            l.Date_of_Birth,
            l.Age,
            l.Gender,
            l.Race,
            l.Nationality,
            l.Cell,
            l.Learner_Alt_Tel,
            l.Learner_Email_Address,
            l.Province_Res,
            l.Status,
            l.SACSSP_Reg_No,
            l.Qualification,
            l.Comments,
            c.Company_Name as Funder_Name
        FROM tbl_Learners l
        LEFT JOIN tbl_Clients c ON l.Funder = c.ClientID
        WHERE {where_str}
        ORDER BY {sort_column} {sort_direction}
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """
    
    query_params = params + [offset, limit]
    rows = query_all(data_sql, query_params)

    return {
        "page": page,
        "limit": limit,
        "total": total_count,
        "items": rows
    }

@router.get("/{learner_id}")
def get_learner_detail(learner_id: int):
    learner_sql = """
        SELECT 
            l.*,
            c.Company_Name as Funder_Name,
            seta.SETA as Seta_Name,
            m.First_Name + ' ' + ISNULL(m.Last_Name, '') as Mentor_Name
        FROM tbl_Learners l
        LEFT JOIN tbl_Clients c ON l.Funder = c.ClientID
        LEFT JOIN tbl_SETA seta ON l.Seta = seta.SetaID
        LEFT JOIN tbl_Mentors m ON l.Mentor = m.ID
        WHERE l.LearnerID = ?
    """
    learner = query_one(learner_sql, [learner_id])
    if not learner:
        raise HTTPException(status_code=404, detail="Learner not found")

    enrollment_queries = [
        ("SAW", "tbl_Intakes_Learners", "tbl_Intakes"),
        ("SAW NQF5", "tbl_Intakes_Learners_SAWNQF5", "tbl_Intakes_SAWNQF5"),
        ("CYCW", "tbl_Intakes_Learners_CYCW", "tbl_Intakes_CYCW"),
        ("CYCW NQF5", "tbl_Intakes_Learners_CYCWNQF5", "tbl_Intakes_CYCWNQF5"),
        ("Community Development", "tbl_Intakes_Learners_CommDev", "tbl_Intakes_CommDev")
    ]
    
    enrollments = []
    for cat_label, enroll_table, intake_tbl in enrollment_queries:
        name_col = "i.Intake_Description" if "CommDev" in intake_tbl else "i.Intake_Name"
        sql = f"""
            SELECT 
                el.ID,
                el.IntakeID,
                el.Invoiced,
                el.Status as Enrollment_Status,
                el.Invoice_No,
                el.Payment_Option,
                '{cat_label}' as Program_Category,
                {name_col} as Intake_Name,
                i.Start_Date,
                i.End_Date,
                i.Province,
                i.Town,
                i.Venue
            FROM [{enroll_table}] el
            LEFT JOIN [{intake_tbl}] i ON el.IntakeID = i.IntakeID
            WHERE el.LearnerID = ?
        """
        try:
            res = query_all(sql, [learner_id])
            enrollments.extend(res)
        except Exception:
            pass

    notes_sql = """
        SELECT NoteID, LearnerID, Date_Created, Notes, [User]
        FROM tbl_Learners_Notes
        WHERE LearnerID = ?
        ORDER BY Date_Created DESC
    """
    try:
        notes = query_all(notes_sql, [learner_id])
    except Exception:
        notes = []

    return {
        "learner": learner,
        "enrollments": enrollments,
        "notes": notes
    }
