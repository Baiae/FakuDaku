# App Name: TaskFlow

## 1. Purpose
A simple personal task manager app that allows a single user to create, view, complete, and delete tasks. Tasks are persisted via a REST API. Designed to demonstrate the full factory pipeline with a real BLoC feature and authenticated API calls.

---

## 2. Target Platforms
- [x] iOS (minimum version: 16.0)
- [x] Android (minimum SDK: 24)

---

## 3. Screen List

| Screen Name | Route Path | Description |
|---|---|---|
| SplashScreen | `/` | Checks auth, redirects to login or dashboard |
| LoginScreen | `/login` | Email/password login form |
| TaskListScreen | `/tasks` | Shows all tasks, FAB to create |
| CreateTaskScreen | `/tasks/create` | Form to create a new task |

---

## 4. Navigation & Routing
Routing library: go_router.

Route guard logic:
- Unauthenticated users → redirect to `/login`
- Authenticated users hitting `/login` → redirect to `/tasks`

---

## 5. Data Models

### User
```json
{
  "type": "object",
  "properties": {
    "id": { "type": "string" },
    "email": { "type": "string" },
    "token": { "type": "string" }
  },
  "required": ["id", "email", "token"]
}
```

### Task
```json
{
  "type": "object",
  "properties": {
    "id": { "type": "string" },
    "title": { "type": "string" },
    "description": { "type": "string" },
    "isCompleted": { "type": "boolean" },
    "createdAt": { "type": "string", "format": "date-time" }
  },
  "required": ["id", "title", "isCompleted", "createdAt"]
}
```

---

## 6. API Contracts

All base URLs use `{{API_BASE_URL}}` from env.dart.

### Login
- **Method:** POST
- **Path:** `/api/auth/login`
- **Request body:**
```json
{ "email": "string", "password": "string" }
```
- **Success response (200):**
```json
{ "id": "string", "email": "string", "token": "string" }
```
- **Error response (401):**
```json
{ "error": "Invalid email or password" }
```

### Get Tasks
- **Method:** GET
- **Path:** `/api/tasks`
- **Headers:** `Authorization: Bearer {token}`
- **Success response (200):**
```json
[{ "id": "string", "title": "string", "description": "string", "isCompleted": false, "createdAt": "string" }]
```

### Create Task
- **Method:** POST
- **Path:** `/api/tasks`
- **Headers:** `Authorization: Bearer {token}`
- **Request body:**
```json
{ "title": "string", "description": "string" }
```
- **Success response (201):**
```json
{ "id": "string", "title": "string", "description": "string", "isCompleted": false, "createdAt": "string" }
```

### Complete Task
- **Method:** PATCH
- **Path:** `/api/tasks/{id}/complete`
- **Headers:** `Authorization: Bearer {token}`
- **Success response (200):**
```json
{ "id": "string", "isCompleted": true }
```

### Delete Task
- **Method:** DELETE
- **Path:** `/api/tasks/{id}`
- **Headers:** `Authorization: Bearer {token}`
- **Success response (204):** empty body

---

## 7. BLoC Definitions

### Feature: auth

**Events:**
- `AuthStarted` — check stored auth state on app launch
- `AuthLoginSubmitted(String email, String password)` — user taps Sign In
- `AuthLogoutRequested` — user taps logout

**States:**
- `AuthInitial`
- `AuthLoading`
- `AuthAuthenticated(User user)`
- `AuthUnauthenticated`
- `AuthFailure(String message)`

### Feature: tasks

**Events:**
- `TasksLoadRequested` — screen opens, load all tasks
- `TaskCreateSubmitted(String title, String description)` — user submits create form
- `TaskCompleteToggled(String taskId)` — user taps complete checkbox
- `TaskDeleteRequested(String taskId)` — user swipes to delete

**States:**
- `TasksInitial`
- `TasksLoading`
- `TasksLoaded(List<Task> tasks)`
- `TasksFailure(String message)`

---

## 8. Authentication
- [x] Email/password via `/api/auth/login` endpoint above
- Store token in memory (no secure storage for MVP)

---

## 9. External Integrations
None for this app.

---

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

---

## 11. UI Constraints
- Theme: Material 3
- Primary color hex: `#6750A4` (Material You default purple)
- No custom animations
- All text uses Theme.of(context).textTheme

---

## 12. Known Constraints / Anti-Patterns to Avoid
- Do NOT call APIs directly from widget build() methods
- Do NOT use setState for business logic
- Do NOT use dynamic types
- Do NOT store the auth token anywhere except the AuthBloc state

---

## 13. Acceptance Summary
The Outcome Approver should see: a splash screen that redirects to a login screen, a login form that accepts email/password and shows a loading indicator while authenticating, a task list screen showing tasks fetched from the API with checkboxes and swipe-to-delete, and a create task form accessible via a floating action button.
