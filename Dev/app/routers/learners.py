from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from app.db import query_all, query_one, execute_non_query, get_db_cursor

router = APIRouter(prefix="/api/learners", tags=["learners"])


class LearnerUpdatePayload(BaseModel):
    Title: Optional[str] = None
    Learner_Initials: Optional[str] = None
    First_Name: Optional[str] = None
    Last_Name: Optional[str] = None
    ID_Number: Optional[str] = None
    Date_of_Birth: Optional[str] = None
    Age: Optional[int] = None
    Gender: Optional[str] = None
    Race: Optional[str] = None
    Nationality: Optional[str] = None
    Citizen_Resident_Status_Code: Optional[str] = None
    CitizenResidentStatusCCI: Optional[str] = None
    Learner_Home_Language: Optional[str] = None
    Socioeconomic_Status_Code: Optional[str] = None
    Disabled: Optional[bool] = None
    Disability_Status_Code: Optional[str] = None
    Alternative_ID_Type: Optional[int] = None
    Learner_Alternate_ID: Optional[str] = None
    Cell: Optional[str] = None
    Learner_Alt_Tel: Optional[str] = None
    Learner_Email_Address: Optional[str] = None
    Qualification: Optional[str] = None
    Mentor: Optional[int] = None
    Funder: Optional[int] = None
    Seta: Optional[int] = None
    SACSSP_Reg_No: Optional[str] = None
    HWSETA_No: Optional[str] = None
    Qual_Cert_Number: Optional[str] = None
    Old_Student_Number: Optional[str] = None
    Status: Optional[str] = None
    Inactive_Date: Optional[str] = None
    Inactive_Reason: Optional[str] = None
    Academic_Development: Optional[bool] = None
    Ac_Dev_RegID: Optional[str] = None
    Comments: Optional[str] = None
    Home_Address_1: Optional[str] = None
    Home_Address_2: Optional[str] = None
    Home_Address_3: Optional[str] = None
    Home_Postal_Code: Optional[str] = None
    Province_Res: Optional[str] = None
    Postal_Address_1: Optional[str] = None
    Postal_Address_2: Optional[str] = None
    Postal_Address_3: Optional[str] = None
    Postal_Postal_Code: Optional[str] = None
    Province_Postal: Optional[str] = None


class LearnerNotePayload(BaseModel):
    Note: str
    Noted_By: Optional[str] = "Web Portal"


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
        params.extend([search_pattern] * 6)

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
            CASE WHEN c.Client_Type = 'Company' THEN c.Company_Name
                 ELSE NULLIF(LTRIM(RTRIM(CONCAT(ISNULL(c.First_Name, ''), ' ', ISNULL(c.Last_Name, '')))), '')
            END as Funder_Name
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


@router.get("/lookups")
def get_learner_lookups():
    def safe_query(sql):
        try:
            return query_all(sql)
        except Exception:
            return []

    return {
        "equities": safe_query("SELECT Equity_Code, Equity FROM tbl_Equity ORDER BY Equity"),
        "nationalities": safe_query("SELECT Nationality_Code, Nationality FROM tbl_Nationality ORDER BY Nationality"),
        "citizen_statuses": safe_query("SELECT Citizen_Resident_Status_Code, Citizen_Resident_Status FROM tbl_Citizen_Resident_Status ORDER BY Citizen_Resident_Status"),
        "languages": safe_query("SELECT Home_Language_Code, Home_Language FROM tbl_Language ORDER BY Home_Language"),
        "socioeconomic_statuses": safe_query("SELECT Socioeconomic_Status_Code, Socioeconomic_Status FROM tbl_Socioeconomic_Status ORDER BY Socioeconomic_Status"),
        "disability_statuses": safe_query("SELECT Disability_Status_Code, Disability_Status FROM tbl_DisabilityStatus ORDER BY Disability_Status"),
        "alternative_id_types": safe_query("SELECT AlternativeID_ID, Alternative_Id, Alternative_Id_Type FROM tbl_Alternative_ID_Type ORDER BY Alternative_Id_Type"),
        "setas": safe_query("SELECT SETAAutoNo, SETAName FROM tbl_SETA ORDER BY SETAName"),
        "mentors": safe_query("SELECT ID, LTRIM(RTRIM(CONCAT(ISNULL(First_Name, ''), ' ', ISNULL(Last_Name, '')))) as Mentor_Name FROM tbl_Mentors ORDER BY First_Name, Last_Name"),
        "provinces": safe_query("SELECT Province FROM tbl_Province ORDER BY Province"),
        "inactive_reasons": safe_query("SELECT Reasons FROM tbl_Learner_Inactive_Reasons ORDER BY Reasons"),
    }


@router.get("/{learner_id}")
def get_learner_detail(learner_id: int):
    learner_sql = """
        SELECT 
            l.*,
            CASE WHEN c.Client_Type = 'Company' THEN c.Company_Name
                 ELSE NULLIF(LTRIM(RTRIM(CONCAT(ISNULL(c.First_Name, ''), ' ', ISNULL(c.Last_Name, '')))), '')
            END as Funder_Name,
            c.Client_Type as Funder_Type,
            c.Primary_Tel as Funder_Tel,
            c.Primary_Cell as Funder_Cell,
            c.Billing_Email as Funder_Email,
            seta.SETAName as Seta_Name,
            NULLIF(LTRIM(RTRIM(CONCAT(ISNULL(m.First_Name, ''), ' ', ISNULL(m.Last_Name, '')))), '') as Mentor_Name,
            eq.Equity as Race_Name,
            nat.Nationality as Nationality_Name,
            crs.Citizen_Resident_Status as Citizen_Status_Name,
            lang.Home_Language as Home_Language_Name,
            ses.Socioeconomic_Status as Socioeconomic_Status_Name,
            dis.Disability_Status as Disability_Status_Name,
            altid.Alternative_Id_Type as Alternative_ID_Type_Name
        FROM tbl_Learners l
        LEFT JOIN tbl_Clients c ON l.Funder = c.ClientID
        LEFT JOIN tbl_SETA seta ON l.Seta = seta.SETAAutoNo
        LEFT JOIN tbl_Mentors m ON l.Mentor = m.ID
        LEFT JOIN tbl_Equity eq ON l.Race = eq.Equity_Code
        LEFT JOIN tbl_Nationality nat ON l.Nationality = nat.Nationality_Code
        LEFT JOIN tbl_Citizen_Resident_Status crs ON l.Citizen_Resident_Status_Code = crs.Citizen_Resident_Status_Code
        LEFT JOIN tbl_Language lang ON l.Learner_Home_Language = lang.Home_Language_Code
        LEFT JOIN tbl_Socioeconomic_Status ses ON l.Socioeconomic_Status_Code = ses.Socioeconomic_Status_Code
        LEFT JOIN tbl_DisabilityStatus dis ON l.Disability_Status_Code = dis.Disability_Status_Code
        OUTER APPLY (
            SELECT TOP 1 Alternative_Id_Type
            FROM tbl_Alternative_ID_Type
            WHERE CAST(AlternativeID_ID AS nvarchar(50)) = CAST(l.Alternative_ID_Type AS nvarchar(50))
               OR Alternative_Id = CAST(l.Alternative_ID_Type AS nvarchar(50))
        ) altid
        WHERE l.LearnerID = ?
    """
    learner = query_one(learner_sql, [learner_id])
    if not learner:
        raise HTTPException(status_code=404, detail="Learner not found")

    enrollment_queries = [
        ("saw", "SAW", "tbl_Intakes_Learners", "tbl_Intakes"),
        ("sawnqf5", "SAW NQF5", "tbl_Intakes_Learners_SAWNQF5", "tbl_Intakes_SAWNQF5"),
        ("cycw", "CYCW", "tbl_Intakes_Learners_CYCW", "tbl_Intakes_CYCW"),
        ("cycwnqf5", "CYCW NQF5", "tbl_Intakes_Learners_CYCWNQF5", "tbl_Intakes_CYCWNQF5"),
        ("commdev", "Community Development", "tbl_Intakes_Learners_CommDev", "tbl_Intakes_CommDev")
    ]

    enrollments = []
    for cat_key, cat_label, enroll_table, intake_tbl in enrollment_queries:
        name_col = "i.Intake_Description" if "CommDev" in intake_tbl else "i.Intake_Name"
        sql = f"""
            SELECT 
                el.ID,
                el.IntakeID,
                el.Invoiced,
                el.Inactive,
                el.Status as Enrollment_Status,
                el.Invoice_No,
                el.Payment_Option,
                '{cat_key}' as category,
                '{cat_label}' as Program_Category,
                {name_col} as Intake_Name,
                i.Start_Date,
                i.End_Date,
                i.Province,
                i.Town,
                i.Venue,
                i.Status as Intake_Status
            FROM [{enroll_table}] el
            LEFT JOIN [{intake_tbl}] i ON el.IntakeID = i.IntakeID
            WHERE el.LearnerID = ?
            ORDER BY i.Start_Date DESC
        """
        try:
            res = query_all(sql, [learner_id])
            enrollments.extend(res)
        except Exception:
            pass

    invoices_sql = """
        SELECT DISTINCT
            i.InvoiceID,
            i.IntakeID,
            i.Intake_Type,
            i.Inv_StartDate,
            i.Date_Finalised,
            i.Inv_Status,
            i.Inv_Total,
            i.Payments_Rec,
            i.Balance_OS,
            i.Payment_Option
        FROM tbl_Invoicing i
        INNER JOIN tbl_Invoice_Transactions t ON i.InvoiceID = t.InvID
        WHERE t.LearnerID = ?
        ORDER BY i.InvoiceID DESC
    """
    try:
        invoices = query_all(invoices_sql, [learner_id])
    except Exception:
        invoices = []

    notes_sql = """
        SELECT ID, LearnerID, Note_Date, Noted_By, Note
        FROM tbl_Learners_Notes
        WHERE LearnerID = ?
        ORDER BY Note_Date DESC, ID DESC
    """
    try:
        notes = query_all(notes_sql, [learner_id])
    except Exception:
        notes = []

    return {
        "learner": learner,
        "enrollments": enrollments,
        "invoices": invoices,
        "notes": notes
    }


@router.put("/{learner_id}")
def update_learner(learner_id: int, payload: LearnerUpdatePayload):
    existing = query_one("SELECT LearnerID FROM tbl_Learners WHERE LearnerID = ?", [learner_id])
    if not existing:
        raise HTTPException(status_code=404, detail="Learner not found")

    data = payload.model_dump(exclude_unset=True)
    if not data:
        return {"status": "no_changes", "learner_id": learner_id}

    set_clauses = []
    params = []
    for col, val in data.items():
        if val == "":
            val = None
        set_clauses.append(f"[{col}] = ?")
        params.append(val)

    params.append(learner_id)
    sql = f"UPDATE tbl_Learners SET {', '.join(set_clauses)} WHERE LearnerID = ?"
    execute_non_query(sql, params)
    return {"status": "updated", "learner_id": learner_id}


@router.post("/{learner_id}/notes")
def add_learner_note(learner_id: int, payload: LearnerNotePayload):
    existing = query_one("SELECT LearnerID FROM tbl_Learners WHERE LearnerID = ?", [learner_id])
    if not existing:
        raise HTTPException(status_code=404, detail="Learner not found")
    note_text = (payload.Note or "").strip()
    if not note_text:
        raise HTTPException(status_code=400, detail="Note text is required")

    noted_by = (payload.Noted_By or "Web Portal").strip()
    now_dt = datetime.now()
    sql = "INSERT INTO tbl_Learners_Notes (LearnerID, Note_Date, Noted_By, Note) VALUES (?, ?, ?, ?)"
    execute_non_query(sql, [learner_id, now_dt, noted_by, note_text])
    return {"status": "created"}


@router.post("/{learner_id}/add-as-client")
def add_learner_as_client(learner_id: int):
    learner = query_one("SELECT * FROM tbl_Learners WHERE LearnerID = ?", [learner_id])
    if not learner:
        raise HTTPException(status_code=404, detail="Learner not found")
    if learner.get("Funder"):
        raise HTTPException(status_code=400, detail="Learner already has a Funder/Client assigned")

    now_dt = datetime.now()
    insert_sql = """
        INSERT INTO tbl_Clients (
            Client_Type, Company_Name, Salutation, First_Name, Last_Name,
            Primary_Tel, Primary_Cell, Billing_Email,
            Address1, Address2, Address3, Address4,
            Status, Profile, Follow_Up_Done, Date_Registered,
            Payment_Type, Preferred_Correspondence, Discount
        )
        OUTPUT INSERTED.ClientID
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    params = [
        "Individual",
        None,
        learner.get("Title"),
        learner.get("First_Name"),
        learner.get("Last_Name"),
        learner.get("Learner_Alt_Tel"),
        learner.get("Cell"),
        learner.get("Learner_Email_Address"),
        learner.get("Home_Address_1"),
        learner.get("Home_Address_2"),
        learner.get("Home_Address_3"),
        learner.get("Home_Postal_Code"),
        "Active",
        "Learner/Funder",
        False,
        now_dt,
        "Monthly",
        "Both",
        0.0,
    ]

    with get_db_cursor(commit=True) as cur:
        cur.execute(insert_sql, params)
        row = cur.fetchone()
        new_client_id = int(row[0])
        cur.execute(
            "UPDATE tbl_Learners SET Funder = ?, ClientID = ?, Added_as_Client = 1 WHERE LearnerID = ?",
            [new_client_id, new_client_id, learner_id],
        )

    return {"status": "created", "client_id": new_client_id}
