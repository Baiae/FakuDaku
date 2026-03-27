# App Name: NoteKeeper

## 1. Purpose

A note-taking app that allows users to view a list of notes, create new notes, and view/delete individual notes. Data is persisted to local storage.

-----

## 2. Target Platforms

- [x] iOS (minimum version: 16.0)
- [x] Android (minimum SDK: 24)

-----

## 3. Screen List

|Screen Name      |Route Path|Description                                |
|-----------------|----------|-------------------------------------------|
|NoteListScreen   |`/`       |Shows all notes, FAB to add a new note     |
|AddNoteScreen    |`/add`    |Form to create a new note (title, content) |
|NoteDetailScreen |`/note/:id`|Displays note details, button to delete   |

-----

## 4. Navigation & Routing

Routing library: go_router.
Use path parameters for the NoteDetailScreen.
When a note is deleted, use BlocListener to navigate back to `/`.

-----

## 5. Data Models

### Note

```json
{
  "type": "object",
  "properties": {
    "id": { "type": "string" },
    "title": { "type": "string" },
    "content": { "type": "string" },
    "createdAt": { "type": "string", "format": "date-time" }
  },
  "required": ["id", "title", "content", "createdAt"]
}
```

-----

## 6. API Contracts

All data persisted to local storage (no backend API required).

-----

## 7. BLoC Definitions

### Feature: notes

**Events:**

- `NotesLoadRequested` — screen opens, load all notes
- `NoteAddSubmitted(String title, String content)` — user submits add form
- `NoteDeleteRequested(String id)` — user deletes a note

**States:**

- `NotesInitial`
- `NotesLoading`
- `NotesLoaded(List<Note> notes)`
- `NotesFailure(String message)`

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
  equatable: ^2.0.5
  shared_preferences: ^2.2.2
  json_annotation: ^4.8.1
  uuid: ^4.3.3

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
- Primary color hex: `#1976D2` (blue)
- No custom animations

-----

## 12. Known Constraints / Anti-Patterns to Avoid

- Do NOT use setState for business logic
- Do NOT use dynamic types

-----

## 13. Acceptance Summary

The Outcome Approver should see: a note list screen, an add note screen, and a note detail screen. Users can add a note, view it in detail by navigating via path parameter, and delete it resulting in navigation back to the list.
