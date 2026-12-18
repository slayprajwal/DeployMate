# DeployMate AI

Pick the kind of error, paste the log or upload a screenshot, and get the cause, the fix steps,
the fixed code and an explanation.

```
deploymate-app/
  frontend/index.html      the website (served by the backend)
  backend/app.py           Flask server: pages + API
  backend/diagnosis.py     known-error matching + Gemini for screenshots / unknown errors
  backend/data/kb.json     the 28 known errors, fixes, fixed code, explanations, checklists
  backend/tests/           API tests (no AI key needed)
  .vscode/                 run, debug and test setup
```

## Run it in VS Code (Windows)

1. **File → Open Folder…** and pick this `deploymate-app` folder.
2. Open the terminal (Ctrl+`) and set up once:
   ```
   python -m venv .venv
   .venv\Scripts\python -m pip install -r backend\requirements.txt
   copy backend\.env.example backend\.env
   ```
3. Open `backend\.env` and put your key after `GEMINI_API_KEY=`
   (create one at https://aistudio.google.com/apikey).
   Without a key, the site still works for the 28 known errors and checklists; AI and screenshots are off.
4. Start it: press **F5** (Run DeployMate AI), or **Ctrl+Shift+B**, or
   ```
   .venv\Scripts\python backend\app.py
   ```
5. Open **http://localhost:5000**

Run the tests: `.venv\Scripts\python -m unittest discover -s backend\tests -v`

## API

| Method | Path | What it does |
|---|---|---|
| GET | `/api/health` | `{ok, ai, model, known_errors}` |
| POST | `/api/diagnose` | form fields `type`, `text`, file `image` (PNG/JPG/WebP/GIF, max 5 MB) → `{result, note}`; also saved to History |
| GET | `/api/history` | newest 300 diagnoses |
| DELETE | `/api/history/<id>` | delete one |
| DELETE | `/api/history` | clear all |

How a diagnosis is picked: a known-error match answers instantly (no AI call) unless a screenshot was
uploaded; screenshots and unknown errors go to Gemini (`gemini-3.8-flash`, change with `DEPLOYMATE_MODEL`);
if AI is off or fails, you get the known match or the checklist for the chosen type, with a note saying why.

History is stored in `backend/deploymate.db` (SQLite). Delete that file to start fresh.

## Add a known error

Add an entry to `errors` in `backend/data/kb.json`: `type`, `pattern` (a regex, case-insensitive),
`title`, `cause`, `fixes` (`step`, `command`), and `code` (`file`, `before`, `after`, `explain`). Restart the server.
