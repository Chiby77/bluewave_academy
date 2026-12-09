# Bluewave Academy v3: platform rework

This guide covers what v3 changes, how each piece works, and what to configure on Railway.

## At a glance

| Area | What's new | Main files |
|---|---|---|
| Design system | One visual language (`bw-` classes), light and dark mode, a new student portal shell, a new public homepage and downloads page | `static/v3/bw.css`, `static/v3/bw.js`, `templates/siteapp/public_base.html`, `student/base_student.html` |
| Exam engine | Server-enforced timer, random question pools, frozen per-attempt paper, attempts policy, access codes, classroom-only papers, negative marking, results release, proctoring, practice mode, 8 question types, test-case grading for code, AI grading fallback chain | `exam_engine.py`, `grading_rules.py`, `exam_views.py`, `exams/take_exam.html`, `static/v3/exam.js` |
| Exam admin | Unified question builder, AI question generator (topic / notes / PDF), CSV & JSON import, live monitor (extend time, force submit, re-grade), duplicate, release results | `admin_exam_tools.py`, `admin/question_form.html`, `admin/exam_*.html` |
| Live classes | Built-in WebRTC video (camera, mic, screen share, chat, raise hand, reactions, host controls, local recording, data saver), optional Jitsi/JaaS for big lectures, attendance | `features_views.py`, `consumers.LiveRoomConsumer`, `live/*.html`, `static/v3/live.js` |
| Private lessons | Students request; admin schedules a 1-on-1 video room with one click | `LessonRequest`, `live/request.html`, `live/admin_requests.html` |
| Code IDE | 34 languages incl. VB.NET, Python, Java, C, C++, C#, JS, HTML/CSS, SQL. Monaco editor, stdin, save/share, AI explain/fix/optimise/convert | `code_runner.py`, `ide/ide.html`, `static/v3/ide.js` |
| Diagram Studio | Turns a written description into an ERD, flowchart, DFD, UML class, sequence, state, mind map or Gantt chart. Pan and zoom, edit the source live, export SVG or PNG at 2× / 4×, save and share | `diagram_engine.py`, `diagrams/studio.html`, `static/v3/diagrams.js` |
| Community | Q&A with categories, tags, votes, accepted answers, AI first answers, moderation | `community/*.html`, `CommunityPost/Reply/Vote` |
| AI Tutor | Full chat page with modes (teach, explain, quiz, model exam answer, code mentor), personalised from the student's weak topics | `tutor/tutor.html`, `features_views.tutor_chat` |
| Downloads | Search/filter by category, level, year; in-page PDF preview; drag-and-drop bulk PDF upload centre for admins | `downloads.html`, `admin/downloads_center.html` |
| AI fallback | One engine tries Groq, then Gemini, then OpenRouter, then any OpenAI-compatible API. A circuit breaker skips any provider that keeps failing. Every AI feature also has an offline fallback | `ai_engine.py` |

## Exam engine lifecycle

```
policy → start_or_resume → autosave (batch JSON) → proctor events → submit → grade_attempt → results
```

* **Time is decided on the server.** Each attempt stores a `deadline`. If a student closes the browser, the clock keeps running. Celery runs `expire_overdue_exam_attempts` every 2 minutes. Students' own page loads also check their overdue attempts.
* **Each student's paper is fixed when they start.** The engine saves `question_order` (including the random pool) and `option_orders` on the attempt, so refreshing the page never reshuffles the paper.
* **Grading never crashes an attempt:**
  * Objective types (`mcq`, `true_false`, `multi_select`, `fill_blank`, `numeric`) are marked by fixed rules in `grading_rules.py`.
    * `multi_select` gives partial credit.
    * `fill_blank` accepts alternatives separated by `|` and multiple blanks separated by `||`.
    * `numeric` allows a set tolerance.
  * For `code` questions:
    * The student's code runs against the question's test cases. Hidden test cases count towards the mark, but their details are never shown to the student.
    * If tests fail, an AI review of the logic can recover up to 30% of the lost marks (method marks).
  * `short_answer` and `essay` answers are marked by the AI chain against the model answer and rubric. If every AI provider is down, a keyword fallback marks them and flags them for review.
  * Instructor overrides (`ExamGrading.admin_overridden`) are kept when an attempt is re-graded.
* The URL names haven't changed (`take_exam`, `submit_exam`, `autosave_exam`, `exam_results`…), so existing links and tests still work.
* The mobile API (`api_exam_take/submit/status`) now uses the same engine. Before this change, it imported a function that didn't exist.

## Live classes

* **Built-in engine:** video and audio go directly between participants' browsers. The server only passes connection messages over `ws/live/<room>/`, using a robust negotiation pattern that handles both sides connecting at once.
  * It suits 1-on-1 sessions and groups of up to about 8.
  * In production it needs `REDIS_URL`, because there are 2 worker processes.
  * Add a TURN server (`TURN_URL`, `TURN_USERNAME`, `TURN_PASSWORD`) so calls also work on strict networks.
* **Large lectures:** set `JITSI_DOMAIN` (self-hosted) or `JAAS_APP_ID` + `JAAS_KEY_ID` + `JAAS_PRIVATE_KEY` (8x8 JaaS). Then choose the *Jitsi* engine when you schedule the session. The public meet.jit.si service can't be used for embedding: it cuts embedded calls off after a few minutes.
* **Who can join:** the host, staff, invitees, students in the linked classroom or course, or everyone (if *open to all students* is ticked). Rooms open 15 minutes before the start time.
* **Recording:** the host can record the class to their own device and paste the replay link into the session afterwards.

## Code execution

| Mode | Languages | Config |
|---|---|---|
| In the browser (always on) | JavaScript (Web Worker, stoppable), Python (Pyodide), SQL (sql.js), HTML/CSS (live preview) | none |
| Server sandbox | All 34 languages | `CODE_RUNNER_BACKEND=piston` + `PISTON_URL` (self-host Piston as its own Railway service) **or** `judge0` + `JUDGE0_URL` / `JUDGE0_KEY` / `JUDGE0_HOST` |

Code never runs on the web server itself. The run endpoints have rate limits: 120 runs per hour in the IDE, and 40 runs per question per attempt in exams.

## Deploying

1. Railway already runs `makemigrations siteapp && migrate`. That creates the new tables (`LiveSession`, `CodeSnippet`, `Diagram`, `CommunityPost`, …) and the new columns on `Exam`, `Question`, `ExamAttempt`, `Answer` and `DownloadResource`. Every new column has a default, so existing exams keep working as they are (2 attempts, results shown immediately).
2. Add the variables you want from `.env.example`: Gemini, OpenRouter, a Piston or Judge0 sandbox, TURN, Jitsi/JaaS.
3. Make sure the Celery worker and beat are running, so overdue papers are submitted automatically.

## Tests

```
python manage.py test siteapp                  # full suite (needs Django)
python -m unittest siteapp.tests.test_grading_rules siteapp.tests.test_v3_pure   # pure, no DB
```
