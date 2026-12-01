import frappe
from frappe.utils import getdate

def execute(filters=None):
    # Validate Filters
    validate_filters(filters)

    # Query to fetch data for Sales Invoices, Sales Returns, Expense Claims, and Payment Entries
    sales_invoices = get_sales_invoices(filters)
    sales_returns = get_sales_returns(filters)
    expenses = get_expenses(filters)
    payments = get_payments(filters)

    # Prepare columns for the report
    columns = [
        "Owner", "Branch", "Total Sales Invoices", "Total Sales Invoice Amount",
        "Total Sales Returns", "Total Sales Return Amount", "Total Expense Claims", 
        "Total Expense Claim Amount", "Total Payments", "Total Payment Amount"
    ]

    # Prepare report data (aggregated)
    data = [[
        filters.get("user", "All"),
        filters.get("branch", "All"),
        sales_invoices["count"], sales_invoices["sum"],
        sales_returns["count"], sales_returns["sum"],
        expenses["count"], expenses["sum"],
        payments["count"], payments["sum"]
    ]]

    return columns, data

def validate_filters(filters):
    if not filters.get('from_date') or not filters.get('to_date'):
        frappe.throw("Date filters are mandatory")

# Function to fetch Sales Invoices count and sum
def get_sales_invoices(filters):
    condition = get_conditions(filters, "si")
    query = """
        SELECT COUNT(*), SUM(grand_total)
        FROM `tabSales Invoice` si
        WHERE si.docstatus = 1
        AND si.posting_date BETWEEN %s AND %s
        {condition}
    """.format(condition=condition)
    result = frappe.db.sql(query, (filters['from_date'], filters['to_date']), as_dict=True)
    return {
        "count": result[0].get('COUNT(*)'),
        "sum": result[0].get('SUM(grand_total)')
    }

# Function to fetch Sales Returns count and sum
def get_sales_returns(filters):
    condition = get_conditions(filters, "si", include_branch=True)  # Branch filter only for Sales Invoices
    query = """
        SELECT COUNT(*), SUM(grand_total)
        FROM `tabSales Invoice` si
        WHERE si.docstatus = 1
        AND si.is_return = 1  # Only sales returns
        AND si.posting_date BETWEEN %s AND %s
        {condition}
    """.format(condition=condition)
    result = frappe.db.sql(query, (filters['from_date'], filters['to_date']), as_dict=True)
    return {
        "count": result[0].get('COUNT(*)'),
        "sum": result[0].get('SUM(grand_total)')
    }

# Function to fetch Expense Claims count and sum
def get_expenses(filters):
    condition = get_conditions(filters, "ec", include_branch=False)  # No branch filter for Expense Claims
    query = """
        SELECT COUNT(*), SUM(ec.total_claimed_amount)  # Changed to use 'total_claimed_amount'
        FROM `tabExpense Claim` ec
        WHERE ec.docstatus = 1
        AND ec.posting_date BETWEEN %s AND %s
        {condition}
    """.format(condition=condition)
    result = frappe.db.sql(query, (filters['from_date'], filters['to_date']), as_dict=True)
    return {
        "count": result[0].get('COUNT(*)'),
        "sum": result[0].get('SUM(ec.total_claimed_amount)')
    }

# Function to fetch Payment Entries count and sum
def get_payments(filters):
    condition = get_conditions(filters, "pe", include_branch=False)  # No branch filter for Payment Entries
    query = """
        SELECT COUNT(*), SUM(pe.paid_amount)  # Changed to use 'paid_amount' for total payments
        FROM `tabPayment Entry` pe
        WHERE pe.docstatus = 1
        AND pe.posting_date BETWEEN %s AND %s
        {condition}
    """.format(condition=condition)
    result = frappe.db.sql(query, (filters['from_date'], filters['to_date']), as_dict=True)
    return {
        "count": result[0].get('COUNT(*)'),
        "sum": result[0].get('SUM(pe.paid_amount)')
    }

# Function to handle dynamic conditions for filters
def get_conditions(filters, table_name, include_branch=True):
    conditions = []
    
    # Apply filters for Salesperson (owner)
    if filters.get("user"):
        conditions.append("{}.`owner` = '{}'".format(table_name, filters['user']))  # Filter by salesperson (owner)
    
    # Apply filters for Branch (custom_branch) - Only for Sales Invoices, not for Sales Returns, Expense Claims, or Payment Entries
    if include_branch and filters.get("branch"):
        conditions.append("{}.`custom_branch` = '{}'".format(table_name, filters['branch']))  # Filter by branch
    
    return "AND " + " AND ".join(conditions) if conditions else ""
