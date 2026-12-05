from fastapi import APIRouter, HTTPException, Query
from typing import Optional
from app.db import query_all, query_one

router = APIRouter(prefix="/api/invoicing", tags=["invoicing"])

@router.get("")
def list_invoices(
    search: Optional[str] = Query(None, description="Search by Invoice ID, Client Name, Intake Type"),
    status: Optional[str] = Query(None, description="Status filter: Paid in Full, Finalised, Cancelled, Invoicing, etc."),
    category: Optional[str] = Query(None, description="Category / Intake Type filter"),
    sort: Optional[str] = Query("InvoiceID", description="Column to sort by"),
    order: Optional[str] = Query("desc", description="Sort order: asc or desc"),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200)
):
    allowed_sorts = {
        "invoiceid": "i.InvoiceID",
        "client_name": "c.Company_Name",
        "intake_type": "i.Intake_Type",
        "inv_startdate": "i.Inv_StartDate",
        "inv_total": "i.Inv_Total",
        "payments_rec": "i.Payments_Rec",
        "balance_os": "i.Balance_OS",
        "inv_status": "i.Inv_Status",
        "payment_option": "i.Payment_Option"
    }
    
    sort_column = allowed_sorts.get(sort.lower(), "i.InvoiceID")
    sort_direction = "DESC" if order.lower() == "desc" else "ASC"

    where_clauses = ["1=1"]
    params = []

    if status and status.lower() != "all":
        where_clauses.append("LOWER(LTRIM(RTRIM(i.Inv_Status))) = ?")
        params.append(status.lower().strip())

    if category and category.lower() != "all":
        where_clauses.append("LOWER(LTRIM(RTRIM(i.Intake_Type))) LIKE ?")
        params.append(f"%{category.lower().strip()}%")

    if search:
        search_pattern = f"%{search.strip()}%"
        where_clauses.append("""
            (CAST(i.InvoiceID as nvarchar) LIKE ? 
             OR c.Company_Name LIKE ? 
             OR c.First_Name LIKE ? 
             OR c.Last_Name LIKE ? 
             OR i.Intake_Type LIKE ? 
             OR i.Payment_Option LIKE ?)
        """)
        params.extend([search_pattern, search_pattern, search_pattern, search_pattern, search_pattern, search_pattern])

    where_str = " AND ".join(where_clauses)
    offset = (page - 1) * limit

    count_sql = f"""
        SELECT COUNT(*) 
        FROM tbl_Invoicing i
        LEFT JOIN tbl_Clients c ON i.ClientID = c.ClientID
        WHERE {where_str}
    """
    total_count = query_one(count_sql, params)[""] if query_one(count_sql, params) else 0

    data_sql = f"""
        SELECT 
            i.InvoiceID,
            i.IntakeID,
            i.ClientID,
            i.[User],
            i.Inv_StartDate,
            i.[Inv_Sub-Total] as Inv_SubTotal,
            i.Inv_VAT,
            i.Inv_Total,
            i.Inv_Status,
            i.Date_Finalised,
            i.Payments_Rec,
            i.Balance_OS,
            i.Discount,
            i.Payment_Option,
            i.Intake_Type,
            i.Deposit_Amount,
            i.Monthly_Instalment,
            i.Special_Comment,
            i.Due_Course_CalMonths,
            i.Due_Deposit,
            i.Due_1stInstal,
            i.Due_Months,
            i.Due_Balance,
            i.Due_Instalments,
            i.Due_Override,
            c.Company_Name,
            c.Client_Type,
            c.Salutation,
            c.First_Name as Client_First_Name,
            c.Last_Name as Client_Last_Name,
            c.Primary_Tel as Client_Tel,
            c.Primary_Cell as Client_Cell,
            c.Billing_Email as Client_Email
        FROM tbl_Invoicing i
        LEFT JOIN tbl_Clients c ON i.ClientID = c.ClientID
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

@router.get("/{invoice_id}")
def get_invoice_detail(invoice_id: int):
    invoice_sql = """
        SELECT 
            i.InvoiceID,
            i.IntakeID,
            i.ClientID,
            i.[User],
            i.Inv_StartDate,
            i.[Inv_Sub-Total] as Inv_SubTotal,
            i.Inv_VAT,
            i.Inv_Total,
            i.Inv_Status,
            i.Date_Finalised,
            i.Cancel_Reason,
            i.Payments_Rec,
            i.Balance_OS,
            i.Not_Linked_toIntake,
            i.Discount,
            i.Deposit_Paid,
            i.Payment_Option,
            i.Intake_Type,
            i.Special_Comment,
            i.Deposit_Amount,
            i.Monthly_Instalment,
            i.E_Learning,
            i.Due_Course_CalMonths,
            i.Due_Deposit,
            i.Due_1stInstal,
            i.Due_Months,
            i.Due_Balance,
            i.Due_Instalments,
            i.Due_Override,
            c.Company_Name,
            c.Client_Type,
            c.Salutation,
            c.First_Name as Client_First_Name,
            c.Last_Name as Client_Last_Name,
            c.Primary_Tel,
            c.Primary_Cell,
            c.Billing_Email,
            c.Address1,
            c.Address2,
            c.Address3,
            c.Address4
        FROM tbl_Invoicing i
        LEFT JOIN tbl_Clients c ON i.ClientID = c.ClientID
        WHERE i.InvoiceID = ?
    """
    invoice = query_one(invoice_sql, [invoice_id])
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    # Fetch Transactions
    trans_sql = """
        SELECT 
            t.ID,
            t.Item_Order,
            t.Charge_Type,
            t.InvID,
            t.Description,
            t.Quantity,
            t.Amount,
            t.LearnerID,
            l.First_Name as Learner_First_Name,
            l.Last_Name as Learner_Last_Name,
            l.ID_Number as Learner_ID_Number
        FROM tbl_Invoice_Transactions t
        LEFT JOIN tbl_Learners l ON t.LearnerID = l.LearnerID
        WHERE t.InvID = ?
        ORDER BY t.Item_Order ASC, t.ID ASC
    """
    transactions = query_all(trans_sql, [invoice_id])

    # Fetch Payments
    payments_sql = """
        SELECT 
            p.ID,
            p.InvID,
            p.Pay_Date,
            p.Description,
            p.Amount
        FROM tbl_Invoice_Payments p
        WHERE p.InvID = ?
        ORDER BY p.Pay_Date ASC, p.ID ASC
    """
    payments = query_all(payments_sql, [invoice_id])

    # Fetch Debtors Notes if any
    notes_sql = """
        SELECT 
            n.NoteID,
            n.InvID,
            n.Date_Created,
            n.Notes,
            n.[User]
        FROM tbl_Inv_Notes n
        WHERE n.InvID = ?
        ORDER BY n.Date_Created DESC
    """
    try:
        notes = query_all(notes_sql, [invoice_id])
    except Exception:
        notes = []

    return {
        "invoice": invoice,
        "transactions": transactions,
        "payments": payments,
        "notes": notes
    }
