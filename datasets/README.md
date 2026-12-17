# Vyapaar AI Dataset Reference

Source: `datasets (2).zip` (supplied by the owner). Extracted CSVs are in this folder. These are the source tables; the live copy is expected in Databricks catalog `vyaapar_ai`. **Do not modify these files.**

## Coverage
- Sales and invoices: **2025-05-01 to 2025-05-25** (about 3.5 weeks; only one month of data)
- Purchase orders and expenses: May 2025
- Collections interactions: 2025-05-03 to 2025-07-21. Supplier interactions: 2025-05-05 to 2025-07-30
- Total sales: about ₹54.98 Cr (20,000 line items). Total pending receivables: about ₹4.33 Cr (250 invoices)

## Tables

| Table | Rows | Key columns | Used by |
|---|---|---|---|
| `customers` | 1000 | CustomerID, DisplayName, ContactName, Email, Phone, Address, PaymentTermsDays, CreditLimit | Collections, Ledger |
| `customer_risk_profile` | 227 | CustomerID, OverdueInvoiceCount, TotalOverdueAmount, AvgDaysOverdue, MaxDaysOverdue, PaymentReliabilityScore, RiskTier (High 98 / Medium 125 / Low 4), PreferredChannel | Collections (Meera) |
| `invoices` | 3000 | InvoiceID, InvoiceDate, CustomerID, TotalInvoiceValue, SalesID_JSON (comma list), Status (Paid 2750 / Pending 250) | Dashboard, Collections |
| `pending_payments` | 250 | InvoiceID, InvoiceDate, DueDate, CustomerID, AmountPending, DaysOverdue | Collections (Meera) |
| `collections_interactions` | 1117 | InteractionID, InvoiceID, CustomerID, Date, Channel (Phone/Email/WhatsApp), ActionType, Notes, Status | Collections history |
| `sales_raw` | 20000 | SaleID, SalesDate, SalesTime, CustomerID, ProductID, Quantity, UnitPrice, TotalAmount | Dashboard, Growth Simulator |
| `products` | 400 | ProductID, ProductName, CategoryID, SupplierID, StandardMarkup, DefaultSellingPrice, Description, UnitOfMeasurement | Price Advisor, Growth Simulator |
| `categories` | 8 | CategoryID, CategoryName, GST_Rate | All product views |
| `inventory` | 400 | ProductID, QuantityInStock, ReorderPoint | Dashboard (low stock), Supplier |
| `price_history` | 109 | ProductID, ChangeDate, OldPrice, NewPrice, ChangePercent, VolumeImpactPercent, RecoveryDays, ProfitMarginChangePercent | Growth Simulator (elasticity), Price Advisor |
| `suppliers` | 40 | SupplierID, SupplierName, ContactPerson, ContactEmail, Phone, PrimaryCategory, ReliabilityScore | Supplier (Aarav) |
| `purchase_orders` | 800 | PO_ID, PODate, SupplierID, ProductID, CostPerUnit, QuantityOrdered, TotalAmountSpent | Supplier, gross-profit cost basis |
| `supplier_interactions` | 177 | SupplierID, Date, Channel, EventType (Order Placed, Price Quote, Delivery Delayed, ...), Notes | Supplier history |
| `expenses` | 500 | ExpenseDate, ExpenseCode (RENT, SALARY, ...), AmountSpent, Description | Dashboard (net profit), Ledger |
| `employees` | 25 | EmployeeID, EmployeeName, JobRole, HireDate, IsActive | Settings / staff |
| `growth_initiatives` | 7 | Title, Category, Status, TargetMetric, TargetValuePercent, ActualValuePercent | Growth Simulator |
| `approval_queue` | 18 | ActionID, AgentType (Pricing/Supplier/Collections/Growth), EntityID, ActionType, RiskTier, Status, ReasoningSummary | **Approvals (owner sign-off on agent actions)** |

## Relationships
```
customers 1─* invoices 1─* sales_raw (via SalesID_JSON) *─1 products *─1 categories
customers 1─1 customer_risk_profile;  invoices 1─0..1 pending_payments 1─* collections_interactions
suppliers 1─* products;  suppliers 1─* purchase_orders *─1 products;  suppliers 1─* supplier_interactions
products 1─1 inventory;  products 1─* price_history
approval_queue.EntityID → PROD / SUP / CUST / INV depending on AgentType
```

## Data-quality notes (to confirm with owner)
1. `sales_raw_backup.csv` **differs** from `sales_raw.csv` (dates and CustomerIDs change). `purchase_orders_backup.csv` also differs in cost and quantity. **Assumption: the non-backup files are canonical.**
2. Phone formats are mixed: `+91XXXXXXXXXX` in `customers`, but `91XXXXXXXXXX` or 10-digit in `customer_risk_profile`. Normalise to E.164 before passing to Bolna.
3. Only one month of sales, so "vs last month" KPIs can't be computed. Use week-over-week instead.
4. These are demo/synthetic records. Phone numbers must **not** be dialled by Bolna unless the owner confirms they are real and that consent exists.
