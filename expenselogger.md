# App Name: ExpenseLogger

## 1. Purpose

A simple personal expense tracker that allows a user to add expenses with a title and amount, view a list of all expenses, and see the total amount spent. Data is persisted via a REST API.

-----

## 2. Target Platforms

- [x] iOS (minimum version: 16.0)
- [x] Android (minimum SDK: 24)

-----

## 3. Screen List

|Screen Name      |Route Path|Description                                |
|-----------------|----------|-------------------------------------------|
|ExpenseListScreen|`/`       |Shows all expenses, total spent, FAB to add|
|AddExpenseScreen |`/add`    |Form to add a new expense                  |

-----

## 4. Navigation & Routing

Routing library: go_router.

No auth required. App opens directly to expense list.

-----

## 5. Data Models

### Expense

```json
{
  "type": "object",
  "properties": {
    "id": { "type": "string" },
    "title": { "type": "string" },
    "amount": { "type": "number" },
    "createdAt": { "type": "string", "format": "date-time" }
  },
  "required": ["id", "title", "amount", "createdAt"]
}
```

-----

## 6. API Contracts

All base URLs use `{{API_BASE_URL}}` from env.dart.

### Get Expenses

- **Method:** GET
- **Path:** `/api/expenses`
- **Success response (200):**

```json
[{ "id": "string", "title": "string", "amount": 0.0, "createdAt": "string" }]
```

### Add Expense

- **Method:** POST
- **Path:** `/api/expenses`
- **Request body:**

```json
{ "title": "string", "amount": 0.0 }
```

- **Success response (201):**

```json
{ "id": "string", "title": "string", "amount": 0.0, "createdAt": "string" }
```

-----

## 7. BLoC Definitions

### Feature: expenses

**Events:**

- `ExpensesLoadRequested` — screen opens, load all expenses
- `ExpenseAddSubmitted(String title, double amount)` — user submits add form

**States:**

- `ExpensesInitial`
- `ExpensesLoading`
- `ExpensesLoaded(List<Expense> expenses)`
- `ExpensesFailure(String message)`

-----

## 8. Authentication

None.

-----

## 9. External Integrations

None.

-----

## 10. Dependencies

```yaml
dependencies:
  flutter:
    sdk: flutter
  flutter_bloc: ^8.1.3
  go_router: ^13.0.0
  http: ^1.2.0
  equatable: ^2.0.5
  json_annotation: ^4.8.1

dev_dependencies:
  flutter_test:
    sdk: flutter
  build_runner: ^2.4.8
  json_serializable: ^6.7.1
  bloc_test: ^9.1.5
  bdd_widget_test: ^1.6.0
```

-----

## 11. UI Constraints

- Theme: Material 3
- Primary color hex: `#2E7D32` (green)
- No custom animations
- All text uses Theme.of(context).textTheme
- Total spent displayed prominently at top of expense list

-----

## 12. Known Constraints / Anti-Patterns to Avoid

- Do NOT call APIs directly from widget build() methods
- Do NOT use setState for business logic
- Do NOT use dynamic types

-----

## 13. Acceptance Summary

The Outcome Approver should see: an expense list screen showing all expenses with title and amount, a total spent summary at the top, a floating action button to add a new expense, and an add expense form that accepts a title and numeric amount.
