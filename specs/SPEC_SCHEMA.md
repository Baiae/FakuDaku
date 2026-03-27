# Spec Schema — Mandatory Template for Spec Authors

> Copy this file. Rename it `[app-name].md`. Fill in every section.
> **Do not leave sections empty or vague.** The Coding Agent cannot ask clarifying questions.
> Ambiguity = hallucination. Specificity = working code.

---

## App Name — [APP NAME]

## 1. Purpose

One paragraph. What does this app do? Who uses it? What problem does it solve?

---

## 2. Target Platforms

- [ ] iOS (minimum version: )
- [ ] Android (minimum SDK: )

---

## 3. Screen List

List every screen the app contains. This is the complete UI surface.

| Screen Name | Route Path | Description |
| --- | --- | --- |
| SplashScreen | `/` | App entry, checks auth state |
| LoginScreen | `/login` | Email/password login |
| DashboardScreen | `/dashboard` | Main home screen |
| [add more...] | | |

---

## 4. Navigation & Routing

Specify the routing library: **go_router** (required — do not change).

Define the route guard logic:

- Unauthenticated users → redirect to `/login`
- Authenticated users hitting `/login` → redirect to `/dashboard`
- [add any additional guards...]

---

## 5. Data Models

Define every entity the app works with. Use JSON Schema format.

### Example User

```json
{
  "type": "object",
  "properties": {
    "id": { "type": "string", "format": "uuid" },
    "email": { "type": "string", "format": "email" },
    "displayName": { "type": "string" },
    "createdAt": { "type": "string", "format": "date-time" }
  },
  "required": ["id", "email", "displayName"]
}
```

### [Model Name]

```json
{
  "type": "object",
  "properties": {
    "id": { "type": "string", "format": "uuid" },
    "name": { "type": "string" }
  },
  "required": ["id", "name"]
}
```

---

## 6. API Contracts

Define every external HTTP call the app makes.
All base URLs must use the placeholder `{{API_BASE_URL}}` — the factory injects the Digital Twin URL at runtime.

### Endpoint — [Name]

- **Method:** GET | POST | PUT | DELETE
- **Path:** `/api/v1/[path]`

- **Request body:**

```json
{}
```

- **Success response (200):**

```json
{}
```

- **Error response (400/401/500):**

```json
{ "error": "string" }
```

---

## 7. BLoC Definitions

For each feature, define the BLoC explicitly. The agent must not invent events or states.

### Feature — [FeatureName]

**Events:**

- `[FeatureName]Started` — triggered on screen load
- `[FeatureName]Submitted(String field)` — triggered on form submit
- [add all events...]

**States:**

- `[FeatureName]Initial` — before any action
- `[FeatureName]Loading` — async operation in progress
- `[FeatureName]Success(DataModel data)` — happy path
- `[FeatureName]Failure(String message)` — error state

---

## 8. Authentication

- [ ] No authentication required
- [ ] Email/password (local)
- [ ] OAuth2 / OIDC (Okta or similar) — if checked, PKCE flow required

If OIDC: specify scopes required: `openid`, `profile`, `email`, [others...]

---

## 9. External Integrations

List any third-party services the app sends data to.

| Service | Trigger | Payload summary |
| --- | --- | --- |
| Jira | User submits bug report | `{ summary, description, priority }` |
| Slack | Alert event fired | `{ channel, message }` |
| [add more...] | | |

---

## 10. Dependencies (Approved Packages Only)

The agent may only use packages from this list. Do not add packages not listed here.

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

To add a package not listed here: request approval from Outcome Approver before authoring the spec.

---

## 11. UI Constraints

- Theme: Material 3
- Primary color hex: `#[XXXXXX]`
- Font: [specify or leave as default]
- No custom animations unless explicitly listed here
- All text must use `Theme.of(context).textTheme` — no hardcoded font sizes

---

## 12. Known Constraints / Anti-Patterns to Avoid

Use this section to explicitly ban anything you've seen go wrong before.

- Do NOT call APIs directly from widget `build()` methods
- Do NOT use `setState` for business logic — use BLoC only
- Do NOT use `dynamic` types — all models must be strongly typed
- [add your own...]

---

## 13. Acceptance Summary (for Outcome Approver)

One paragraph describing what "done" looks like. What should the Outcome Approver see when they open the app?
