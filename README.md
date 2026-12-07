# Assignment Submission Checker

Review whether Python, marimo, or Jupyter submissions **run** and whether **every assignment part is answered**, without scoring the accuracy of the work. The main app is assignment independent. Assignment 7 (Sentiment and Plot) and Assignment 8 (Reading Difficulty) have supplied checklists based on the assignment PDFs.

**[Open the free browser app → https://hopebestworld.github.io/AutoGrader/](https://hopebestworld.github.io/AutoGrader/)**

The GitHub Pages app runs Streamlit and supported Python submissions in your browser. No local installation, account, API key, paid backend, or AI service is required.

## Quick start: check submissions in the browser

1. [Open the app](https://hopebestworld.github.io/AutoGrader/) in a current desktop browser. Allow time for the initial Python runtime download.
2. Select the Assignment 7 or 8 checklist, or upload your assignment instructions as PDF, text, Markdown, or checklist JSON. Review the extracted requirements under **Review or edit the requirement checklist** before using them. The draft keeps recognizable examples and optional guidance in the source description. A standalone marimo setup check looks for a marimo import in readable Python source.
3. Upload the **Canvas submissions ZIP**, including the students' executable source files and the documents/data they used. Each student's bundled files stay with that student and take precedence over generated inputs. Saved outputs alone cannot be executed.
4. Click **Run submissions**. No execution mode selection is needed: the app attempts to run with supplied files first and retries with test substitutes if a supported file or helper is missing. It runs detected entrypoints in fresh browser workers and returns results to the Streamlit table. Expand the browser diagnostics panel below the app for progress or advanced controls.
5. Read **Runs?**, **Test inputs**, **Reason**, and **Next step** for each student. **Yes — with mocks** means the tested code path finished with the recorded substitutes. **Unknown** means the available inputs or browser environment prevented a determination. See [Understanding run outcomes](#understanding-run-outcomes) for the other result categories.
6. Inspect the evidence for each assignment part and record completion decisions separately. Click **Download shareable TA report (HTML)** before closing or refreshing the page. Share that single file with another TA: it opens offline with run results, a column for every assignment part, and the evidence and notes. Original submission files are kept separate.

Mock mode can generate supported data files and supply defined helper/API test doubles. Every substitution is recorded; original submissions and their assertions remain intact. A successful mock run verifies the tested path with those substitutes. Original data/helper/model behavior and assignment completion still need separate review. Unknown helper APIs or incompatible code may require a compatible fixture or the native edition.

**When students include their actual documents:** the checker uses matching supplied files in both provided-input and mock modes. Exact paths take precedence. A unique case-insensitive basename can be staged at the referenced location, including an absolute laptop path. A unique numbered-upload name such as `book-1.txt` can also satisfy `book.txt`, with a recorded version assumption. File contents stay unchanged and path adjustments are logged. Different filenames or multiple candidate versions require an explicit mapping. Ambiguous supplied inputs are not replaced by generated data. A real book can still be tested with a mock course helper or lexicon when those are missing. The table and downloads list **Supplied files referenced** and **Mocks substituted** separately. This inventory identifies matched references; it does not prove every conditional code path read each file.

File-existence guards also support unambiguous module/local string constants, such as `LOCAL_FILE = 'Assignment8/book.txt'` followed by `Path(LOCAL_FILE)`. The checker stages a uniquely matching supplied document before the guard runs; parameters, dynamic values and conflicting assignments remain unresolved. A failed fallback branch does not prove a program cannot run with its intended file. Record the inputs/runtime that failed, then retest with the matching supplied files before attributing the failure to student code.

## Free GitHub Pages deployment

This repository includes a **Stlite browser edition**, using the same approach as OpenFLASH. GitHub Pages hosts static files, while Python/Streamlit run in the visitor's browser. No account, organization, paid backend, or local Python installation is required to use the published site.

1. In this GitHub repository, open **Settings → Pages** and choose **GitHub Actions** as the build source. If you do not see those settings, a repository administrator must enable them. GitHub Pages is free for public repositories on GitHub Free; private repository Pages availability depends on the account plan. The site itself should not be treated as private storage.
2. The **Deploy browser app to GitHub Pages** workflow runs on pushes to `main`. If enabling Pages after the push, open **Actions**, select that workflow, and click **Run workflow**. It builds from an explicit allowlist of app sources and assignment checklists; it never bundles uploaded submissions, reports, repository history, secrets or the Python environment.
3. Open [https://hopebestworld.github.io/AutoGrader/](https://hopebestworld.github.io/AutoGrader/) after a successful deployment. Subsequent pushes to `main` update the site automatically. Deployment progress appears in the repository's [Actions tab](https://github.com/HopeBestWorld/AutoGrader/actions/workflows/pages.yml).

**Browser capabilities:** assignment PDF/text/JSON checklists, Canvas ZIP grouping, syntax/code/prose inspection, evidence and completion decisions, provided-file prerequisite inventory, original-file inspection/downloads, and exported JSON reports. ZIP files are handled in the browser's virtual filesystem; the app does not upload them to an autograding backend. The site downloads Stlite/Python/packages from external CDNs. Prerequisite package availability describes the browser runtime, not a separate server.

**Execution options:** the Pages app uses a browser worker to execute supported Python code, including a limited marimo adapter and mock inputs. Its Streamlit button starts that same runner and imports the results. Full native marimo/Jupyter execution and packages requiring native processes need the [native Streamlit edition](#start-the-native-streamlit-edition); its separate native execution controls are disabled on Pages. Browser limitations are reported as undetermined outcomes rather than student failures.

### Stay entirely in GitHub Pages

Click **Run submissions** to perform supported browser smoke tests without downloading a Colab notebook, installing local software or using a paid service. Shared course-files and student-specific ZIPs in the main app are also staged into browser execution copies. Student files take precedence, followed by personal resources, then shared files. Personal resources require one folder per exact Canvas student key. Supporting files are added after evidence review, so instructor helpers are not counted as student answers. Changing a supporting ZIP invalidates the previous browser execution results; review decisions remain intact.

With automatic mocks enabled, recognized package/model setup calls can use **labeled browser adaptations**. The supported calls are `subprocess.check_call([sys.executable, '-m', 'pip', 'install', ...])` for plain names from `numpy`, `pandas`, `altair`, `pronouncing`, and `spacy`, plus the exact spaCy `download en_core_web_sm` command. The adapter checks available modules and the reviewed model fixture. Native installers and model downloads do not run. Unknown commands, flags and APIs remain unsupported.

The reviewed `truststore.inject_into_ssl()` setup double records the call without performing native system SSL injection. It changes no SSL classes, trust roots or certificate-validation settings. Other `truststore` APIs remain unsupported. The result says **Yes — adapted browser smoke test**, with **Setup scope: Adapted — native setup unverified**. This establishes that the tested application body finished with the substitutions, not that the unchanged native setup works.

Supplied documents are tried first. If a supplied-document alias for the reviewed `readability_tools.fetch_url` API fails a text-marker lookup, the app can retry once in a fresh execution copy with a separate synthetic URL-input fixture. Literal text boundaries and bounded passage indices can shape fixtures; expected computation outputs are never copied. The supplied document and its earlier failed/inconclusive attempt are retained unchanged in `original_input_attempt`. The result explicitly identifies the synthetic-input test. Assertions and unrelated failures do not trigger this fallback.

Every detected submission can receive an execution result, including genuine errors and unsupported cases. Undefined variables, invalid logic and arbitrary native-only operations do not become successful runs. Colab/native validation is an optional route for checking unchanged native behavior; it is not required for these adapted browser tests.

### Free browser execution and no-AI assignment checks

Uploads made in the Streamlit review panel are also copied to the execution panel with the current checklist, avoiding duplicate uploads. The review-only table now says NOT RUN rather than execution unavailable; it is not an execution report. Synthetic input generation is selected by default in the execution panel and can be unchecked. Actual missing helper modules/files are listed in each blocked execution result.

The Streamlit interface is the primary Pages interface. After uploading the ZIP and instructions, click **Run submissions**. It starts the browser worker and automatically imports results back into the Streamlit table and JSON export, verifying the archive/checklist hashes. The collapsible browser diagnostics panel shows progress and retains advanced controls. Both interfaces use the same browser runner; native Python execution remains separate.

The diagnostics panel accepts a submissions ZIP and assignment PDF/text/JSON. Click **1. Extract parts and review ZIP** to extract numbered requirements and collect candidate code/prose evidence. Expand student results to select students and entrypoints, then click **2. Run detected entrypoints**. Download the combined report with execution logs and per-part evidence. The fallback Assignment 7/8 checklists work when no instructions are uploaded. For scanned/unstructured instructions, supply a text or JSON checklist; inspect extracted parts before relying on them. No AI service, API key, organization, or paid backend is used.

Each execution starts in a fresh Pyodide Web Worker. Review prepares a separate execution ZIP for each student, so a run receives only that student's files. These temporary archives stay in session memory and are excluded from downloadable reports. Python/package loading has its own 180-second startup deadline; the code's execution limit (120 seconds by default) starts when runtime loading finishes. Workers are terminated and handlers/timers released on completion, failure or timeout. Ordinary Python runs as submitted with real assertions/errors. Supported Pyodide packages are loaded from their published distribution. A limited marimo adapter executes submitted cell function bodies in returned-variable dependency order and supports basic markdown/stack display primitives. It **does not provide native marimo graph validation, reactive behavior, arbitrary UI APIs or native notebook exports**. Missing helpers/data, unavailable packages, interactive APIs, disabled cells and unsupported notebook structures remain blocked. Jupyter kernels are not supported. Optional synthetic data tests are marked as mocks, with manifests, and never verify original-input behavior. Missing helper APIs are not invented.

Transient worker/startup failures can retry once automatically in a fresh worker. Execution timeouts and Python code errors do not automatically rerun. **Retry interrupted runs** retries only timeouts/runtime interruptions and retains successful runs and code-error results. It is available in the main Streamlit results and browser diagnostics. Retry history, loading/execution phase and timing are retained in JSON. Browser memory exhaustion is inconclusive. Unsupported native setup (such as subprocess package installation) and genuine Python errors remain distinct.

Assignment coverage uses deterministic evidence retrieval. Each part reports candidate, partial or missing evidence; code can use different wording, copied prompts can match, and required method counts or substantive written answers need inspection. No student is automatically marked complete. Record manual completion decisions in the main Streamlit interface. Browser success only establishes the tested browser-compatible code path; this cannot guarantee every Python package, assignment or submission will run. Student code can access the network; only run submissions you are authorized to test. Browser workers have no grader backend credentials.

Use a current desktop browser and allow time for the initial runtime download. Expanded archives are limited to 128 MiB in the browser edition. Reports and uploaded files are session memory; download reports before closing/reloading. The free Pages deployment has no persistent student-data storage, login system or paid services.

To reproduce the static build:

```bash
python scripts/build_pages.py
# Generated files are in dist/. Publish that directory with GitHub Pages.
```

## Start the native Streamlit edition

Use this edition for native Python, marimo, and Jupyter execution, shared course-files ZIPs, student-specific resources, and custom mock-fixtures ZIPs. These resource uploads are used by the native runner; the Pages worker currently uses files in the submissions ZIP and its supported automatic mocks. Both editions use the same review interface and keep execution outcomes separate from completion decisions.

Use Python 3.11+ and `uv`:

```bash
cd /workspace/AutoGrader
export UV_CACHE_DIR=/workspace/.cache/uv
export XDG_CACHE_HOME=/workspace/.cache
export MPLCONFIGDIR=/workspace/.cache/matplotlib
uv sync --frozen
uv run --frozen streamlit run app.py --server.headless=true --browser.gatherUsageStats=false
```

For checkouts outside this cloud environment, change the working directory and cache paths as needed. Dependencies include PDF extraction, Jupyter execution, `pronouncing`, the English spaCy model, and optional readability libraries used by the supplied submissions. Instructor course files are separate from Python dependencies. The older Assignment 5 tool remains in `assignment5-checker/` with its own environment.

For Canvas text submissions that link to Python files, save the HTTPS Canvas course or assignment address once. In the native app, use **Canvas-linked Python files**. On GitHub Pages, use **Save Canvas address** beside **Canvas submissions ZIP** in the Streamlit app. Then upload the original Canvas ZIP and use the usual review or run button. AutoGrader can follow file links with download verifiers on Cornell Canvas and `*.instructure.com`. The **Python syntax** column in CSV and HTML reports indicates which files parsed, had a syntax error, or were unavailable. AutoGrader searches readable linked Python files for checklist evidence during the syntax check without executing the code.

If a review finds linked Python files before you set the Canvas address, they appear as awaiting a syntax check. Set the address to resume the check on the current ZIP.

The results heading shows **Submission results in progress** while AutoGrader checks the current submission batch. Download the report after the heading returns to **Submission results**.

GitHub Pages checks links in the browser. Canvas and its file host must allow the browser to read the downloads. If the browser blocks a download, the local app can check the same ZIP. The optional linked-syntax JSON transfer is available for bringing those results into a Pages report. If Canvas requires sign-in or a link has expired, download the original files from Canvas and include them in the ZIP.

## Use the same app for a new assignment

1. Select an existing checklist, or upload the assignment PDF, a text checklist, or a previously saved JSON checklist. PDF and text uploads draft keywords, criteria, and evidence types for each extracted requirement. Scanned PDFs need an OCR/text checklist. Review the extracted checklist: compound requirements, quantitative thresholds, conditional requirements, and optional work must be represented accurately. You can split a part into multiple requirements in the JSON editor. No app changes are needed.
2. Upload the Canvas submissions ZIP. Canvas IDs group multiple files, including late submissions and nested ZIPs. Files without Canvas identifiers go into `UNMATCHED_REVIEW` and are excluded from batch execution.
3. In the local app, enable execution and click **Review and run submissions** to review the uploaded archive and test detected entrypoints in one step. It tries supplied inputs first and retries once with mocks when it detects a supported missing file or helper. For static review, click **Review submissions (no code execution)**. Then use **Check missing prerequisites (no execution)** to inventory potential missing helpers, packages, models, literal input paths and dynamic inputs without importing student code. Inspect candidate code/prose evidence, line or cell locations, syntax, imports, input path literals, attachments and raw text word counts. Open/download originals in the student inspector. A raw attachment word count is not proof of the length of the text actually analyzed.
4. Upload a **shared course-files ZIP** when needed. Place helper modules at its root and retain expected subdirectories. The shared ZIP is used only for execution and does not count as student answer evidence. Student files take precedence; conflicts are logged. Use a separate shared ZIP for each assignment.
5. Optionally upload a **student-specific files ZIP** with one folder per exact Canvas student key (for example `smith_12345/book.txt`). This supplies different data/helpers to each student without sharing them with classmates. Precedence is original student files, then student-specific resources, then shared instructor files. Recheck prerequisites after supplying files. To execute, enable execution, choose students, inspect/select their entrypoints, and click **Run selected entrypoints**. Marimo/Jupyter notebooks are selected by default. A single plain Python script is selected automatically; multiple plain scripts require choosing the main file. Each entrypoint gets a fresh temporary copy, the instructor files, and a timeout. The default provided-input mode does not modify originals, install packages requested by students, repair code, flatten notebooks, inject mock data/models, suppress exceptions or guess dataset substitutions. The separately selected mock mode below can create explicitly labeled synthetic inputs. Optional exact path mappings are applied only to literal strings in disposable Python copies, with a change log.
6. Review every criterion, evidence and actual outputs. Mark each part **Complete**, **Incomplete**, **Not applicable**, or **Needs review**, and add notes. Download the JSON report to retain the checklist, evidence, reviewer decisions, logs, input archive hash and execution configuration. Download executed HTML/Jupyter artifacts separately. Session state is in memory, so download before leaving/restarting; downloaded reports are records, not currently importable sessions.

### Shared course files for these assignments

Assignment 7 requires the actual instructor toolkit (with the module name used by students, often `sentiment_toolkit.py`) and lexicon data, for example:

```text
sentiment_toolkit.py
 data/bingliu.csv
 data/syuzhet.csv
 # plus other real course data referenced by submissions
```

Assignment 8 uses the instructor-provided `readability_tools.py`. In provided-input mode, supply the real module at the ZIP root. Automatic browser checks and explicitly selected native mock tests can use the bundled, limited readability API test double when that module is missing. It preserves supplied text, calculates fixture features, and records its synthetic NLP/reference/model assumptions. An existing student or instructor module takes precedence. Unknown APIs remain unsupported.

If the grader does not possess those originals, **the real run cannot yet be verified**. Ask the student/instructor to provide the named resources, or obtain the exact public dataset from its authoritative source yourself and upload it. The preflight report is downloadable as a resource request. Actual execution failures also extract missing module/file names and recovery steps. Arbitrary import names are never automatically installed from PyPI (a course helper can share a package name), and no synthetic data or replacement helper code is generated in the default provided-input mode. Conditional imports and generated inputs are marked as potential requirements; preflight does not refuse execution based on a static guess. A successful provided-input check is established only by an actual rerun with real resources; mock smoke tests are a separate, limited result. When contacting students for files, request their input data, local helper modules, dependency versions and expected entrypoint; do not request credentials.

### Mock smoke tests when original inputs are unavailable

In the native edition, select **Execution mode → Mock inputs — smoke test only**, enable execution, and run selected entrypoints. This runs the actual submitted program or native notebook, with assertions and errors still active. On Pages, use **Run submissions** for the supported browser execution path. Both modes check whether a code path can execute with substitute inputs; they cannot prove the original data/helper code would work or that all required analysis ran.

- Missing literal text, CSV/TSV, JSON/JSONL/NDJSON and corresponding gzip inputs can be generated automatically. Text defaults to an approximately 18,000-word deterministic synthetic corpus (configurable 100–200,000); tables use synthetic rows with default fields and field names inferred from code. `load_lexicon` / `load_emolex` calls can receive small synthetic sentiment lexicons. These are smoke-test guesses, not real schemas or real research data. Generation is bounded to 64 files / 16 MiB.
- If a particular schema or helper interface is required, upload a **mock-fixtures ZIP** with correctly shaped synthetic data or compatible Python test doubles at the paths expected by the submission. For example, a missing `course_helper.py` can be supplied as a deliberately simplified mock of its documented API. No arbitrary missing helper is automatically replaced with a permissive stub: unknown return types and no-op implementations could hide student errors. The test double's code and its assumptions should be reviewed.
- Original student files, provided student resources, shared real files and installed Python modules take precedence over mocks. Only disposable execution copies receive substitutions. Mock fixtures are never included in the student completion evidence.
- Every generated/copied mock is recorded with origin, path, content hash and generated format/schema. Exact external path literals can be redirected to generated files inside the disposable copy; those path changes are logged. Composed/dynamic paths, remote downloads, binary formats and unknown helper APIs may still require fixtures or explicit mappings. They remain unresolved rather than silently skipped.
- Results explicitly say **MOCK SMOKE TEST PASSED / FAILED / BLOCKED / TIMEOUT**. A pass says **ORIGINAL INPUTS UNVERIFIED**. A mock incompatibility or failure does not prove the code would fail with the real inputs. If no substitutions were needed, the report says **PROVIDED INPUTS** and records that mock mode was requested.
- The app retains the latest provided-input and mock attempts separately. JSON reports include the full substitution manifest; downloadable mock HTML/Jupyter outputs carry a visible warning and `mock-` filename. Neither a mock pass nor its generated outputs marks any assignment part complete.

A missing Python helper can still block a test until a compatible test double is supplied. Mocking data is a useful partial check, not a universal substitute for unavailable executable code.

### What the results mean

Execution and completion are independent:

- **RAN SUCCESSFULLY — REVIEW OUTPUTS**: the Python process or native notebook execution returned zero. Review disabled cells, stop calls, caught exceptions, empty results, and outputs; zero exit does not prove every required operation occurred.
- **BLOCKED — DEPENDENCY / ENVIRONMENT** or **MISSING FILE / PATH**: inspect the retained log and provide the real prerequisite before retrying. No negative completion judgment is inferred.
- **SYNTAX ERROR**, **EXECUTION FAILED**, **TIMEOUT — INCONCLUSIVE**, and **CHECKER / STAGING ERROR** remain distinct.
- **EVIDENCE FOUND**, **PARTIAL EVIDENCE**, and **NO MATCH FOUND** describe search results, not grades. Code and prose can be required separately. Comments and headings alone do not count as answers. Matches can still include copied prompts or unused code; alternative wording can be missed.
- **COMPLETE (reviewed)** appears only after all applicable parts are marked complete. Keyword matches and successful execution never automatically mark a submission complete. Semantic completeness (including whether prose answers the question, four distinct methods were actually displayed, or predictions preceded analysis) cannot be reliably proved by static matching. The tool surfaces evidence for those decisions and does not grade accuracy.

For other assignments, checklist files have this shape:

```json
{
  "title": "My assignment",
  "requirements": [
    {
      "id": "part-1",
      "title": "Part 1: Analyze and discuss",
      "description": "Implement the analysis and explain the results.",
      "keywords": ["analyze", "compare", "findings"],
      "evidence_types": ["code", "prose"],
      "criteria": ["Analysis is implemented.", "Written discussion is supplied."]
    }
  ]
}
```

`keywords`, `evidence_types`, and `criteria` are optional lists. With no keywords, search terms are derived from the requirement text. Empty `evidence_types` allows either kind. These are search hints, not mandatory APIs or automatic assertions.

## Batch CLI and validation

```bash
uv run --frozen python check_submissions.py \
  --assignment assignments/assignment-7.json \
  --submissions /path/to/submissions.zip \
  --output /path/to/report.json
```

Use `--execute --mock` for an explicitly labeled smoke test; optionally add `--mock-fixtures /path/to/mock-fixtures.zip --mock-words 18000`. Mock fixtures require `--mock`. The CLI also includes the non-executing prerequisite inventory in every report. Add `--resources /path/to/student-files.zip` for student-specific files. Add `--execute --shared /path/to/course-files.zip --timeout 120` to run code. Repeat `--student studentname_12345` to select students. With execution disabled, no student code or imports run. CLI reports exclude binary artifacts; use the app to download executed outputs. The CLI exits successfully when it creates a report; student failures are recorded in the report rather than presented as passing tests.

```bash
uv run --frozen python -m unittest discover -s tests -v
```

The browser worker lifecycle tests use Node's built-in test runner:

```bash
node --test tests/worker-client.test.mjs
```

Tests exercise archive safety/grouping, generic requirement extraction, evidence/decision separation, Python and native marimo/Jupyter success and failure, shared files, path mappings, timeouts, credential inheritance, and the Streamlit review/execution workflow.

## Execution boundary

ZIP extraction rejects traversal and symlinks, limits nested depth to four, and applies a shared 2 GiB / 10,000-entry expansion budget. Child processes receive no account/API environment credentials, stdin is closed, and POSIX timeout cleanup kills the process group. Logs retain their last 2 MB; generated artifacts are retained only up to 30 MiB.

**Temporary directories are not a security sandbox.** Student programs run with the machine account's filesystem/network permissions. Use a disposable isolated worker without sensitive files for execution; the app explicitly requires opting in. This app does not supply a hardened multi-user execution service.

### Browser compatibility fixes and bundled helper mocks

The browser adapter supports `app.setup`, identity `app.function` decorators, and Path-valued `mo.notebook_dir()`. Return statements inside nested helper functions are not mistaken for cell exports. In mock mode, a missing `sentiment_toolkit` may receive the bundled simplified test double (text segmentation, lexicon scoring/ranking and chart display). It is explicitly manifested as a **BUNDLED MOCK HELPER**, never supplied in real-input mode, and never replaces an existing helper. The sentiment helper’s classifier/LLM convenience functions remain unsupported; the separate, explicitly enabled model-API test double below covers a defined chat-generation contract. Other unknown helper APIs still require their original implementation or a compatible fixture. A smoke-test pass does not validate the actual instructor library or original datasets.

### Interpreting unsuccessful browser checks

Each run keeps its traceback and now includes a failure category and suggested next action. Unknown browser APIs/dependencies are blocked, while an index/key failure with synthetic inputs is **mock input / code mismatch — inconclusive**, not proof of a failure with original data. Numeric sliders can be tested at their declared initial values; every tested default is recorded and reactive interaction is not tested. The mock corpus starts with a 30,000-word target in the browser controls and can grow based on explicit passage indices/segment sizes, bounded at 200,000 words and the existing byte budget. Those sizing assumptions are recorded. Original text is never overwritten and code assertions are never disabled. Imported legacy reports and timeouts lacking a file field are normalized so one incomplete result cannot crash the table/export.

## Understanding run outcomes

The main table now has **Runs?**, **Test inputs**, **Reason**, and **Next step** columns, a batch count, an outcome filter, and a plain-language CSV download. Detailed tracebacks remain in the student inspector. Original execution records are preserved in the JSON export alongside `run_summary` and `execution_counts`.

- **Yes — with mocks** means the entrypoint finished on the documented synthetic inputs/helper doubles and tested UI defaults. It does not verify the original files, original helpers, native marimo behavior, accuracy, or completeness.
- **Yes — with supplied inputs** means this tested input/runtime path finished.
- **Yes — with mock model API** means the caller finished with synthetic model replies from the supported test double. No real model or AI inference ran.
- **Unknown** means a missing resource, browser limitation, time limit or incompatible test inputs prevented a determination. It must not be counted as failed student code.
- **Error — test stopped** means an error stopped the particular tested run. With mocks, matching original inputs may behave differently.
- **Not tested** means no attempt occurred, for example because executable source was missing. Saved output snapshots cannot replace source code.

Several recorded attempts are summarized conservatively: one successful attempt does not hide another attempt's failure or block.

## Downloading results and sharing with another TA

### Finish checks that the browser cannot determine

Under **How to check the remaining submissions**, the app lists the source file, cell/line, unresolved declared variables and native-only calls. These are static hints. Generated marimo signatures can contain stale or conditional arguments: the updated browser adapter leaves absent names unbound and reports an error only if the tested cell body reads them. No placeholder values are injected. If a required name is actually read before it is defined, obtain a corrected submission with the right definition/export and rerun the new ZIP; adding data files does not create Python variables.

For optional validation of unchanged native operating-system processes, package-install commands or system SSL configuration, use **Optional: native Python validation with Google Colab**:

1. Download **native follow-up notebook**, open [Google Colab](https://colab.research.google.com/), and choose **File → Upload notebook**.
2. Run **Install checker**, then **Upload files**. Upload the same original Canvas submissions ZIP. Optional instructor course-files and student-resource ZIPs can be uploaded together.
3. Review the student keys and settings. Enable **EXECUTE_STUDENT_CODE**, then run **Check remaining submissions**. Only unresolved entrypoints are selected by default. Native Python runs the original code, including subprocess calls and the real `truststore` package. Supported missing inputs/course helpers can use labeled mocks; assertions, installation failures and undefined-name errors remain active.
4. Run **Download results** for a fresh TA ZIP. Extract `submission-report.json`, upload it under **Import native follow-up results** in the Pages app, then click **Apply native follow-up results**. The ZIP/checklist hashes must match. Current completion decisions are preserved. Earlier attempts stay in `execution_history`; the table summarizes the new active results. A subsequent browser run supplies new active browser results.

This is an optional free CPU runtime, requires Google sign-in, and is subject to Colab's free availability limits. No GPU, paid AI or hosted grader server is needed. The notebook includes your current report and an allowlisted snapshot of checker source; keep it with the grading team. The Pages app sends nothing to Google automatically. Use a fresh runtime without Drive mounts or secrets: student code runs with runtime filesystem/network permissions, not inside a security sandbox. Original uploaded files are sent to Colab only when you choose them in its upload dialog.

Native execution may reveal further data, helper or code problems after a browser blocker is removed; a native follow-up does not guarantee success. Synthetic input/helper mismatches stay inconclusive. Each test applies only to its recorded inputs/runtime and never marks assignment parts complete.

With an existing native checkout, the same follow-up can run from the CLI:

```bash
uv run --frozen python native_followup.py --report submission-report.json --submissions submissions.zip --output native-results --execute
```

Omit `--execute` to print the follow-up plan without running code. Use `--student` repeatedly to choose unresolved students, `--shared` / `--resources` for course or personal ZIPs, and `--provided-inputs` to disable automatic mocks. The original archive checksum is checked before any execution.

### Share one readable report

Choose **Download shareable TA report (HTML)** in the main Streamlit interface. Send the resulting `TA-report.html` to the other TA, who can open it in a browser without an account, installation, internet connection, or extracting a ZIP.

The report starts with a class overview: one student per row, their run result, and one column for every assignment part. Supplied-input passes, mock-input passes, adapted browser tests, errors, and undetermined runs have distinct labels. Part badges distinguish **Complete / Incomplete (reviewed)** from automatic evidence that still needs inspection. This keeps a successful smoke test separate from a completion decision.

The receiving TA can:

- Search by student name, Canvas ID, or filename; filter by run result and review status; and sort to see work needing attention first.
- Click a student or part badge to inspect criteria, candidate excerpts, file/line locations, execution details, and reviewer notes.
- Use **Download class CSV** inside the report for a combined spreadsheet with run results and a column for each assignment part. This always includes the full class, regardless of filters.
- Use **Print overview / PDF** for a compact copy of the currently visible class matrix.

The HTML is a report-only snapshot. It includes evidence excerpts and run records, without embedding the original submissions ZIP or executing student code. Share the original ZIP separately when the next TA needs the full code or documents. To change decisions, record them in the app and export a new report; reports cannot currently restore a review session.

For a spreadsheet like the sample exports, choose **Download combined results CSV** in the app. It puts each student's run result, test inputs, checkmark/cross counts, parts to check first, and all assignment-part statuses in one row.

CSV part cells default to **✅** when candidate evidence is found for the required answer types and **❌** when evidence is missing, partial, or unassessed. **?** means the source needed for a check was unavailable. Recorded **Complete / Incomplete** decisions override the automatic defaults. An explicitly **Not applicable** part uses **➖**. The same symbols appear in the overview and detailed checklist CSVs, including the CSV downloaded from the HTML report. Automatic symbols are a starting checklist for the TA. Detailed evidence and recorded review decisions remain in the HTML and JSON reports.

### Other export formats

Expand **More export formats and full execution records** for individual detailed spreadsheets, JSON records, or **Download TA handoff ZIP**. The ZIP includes:

| File | Use |
| --- | --- |
| `START-HERE.txt` | Brief instructions and a guide to interpreting the results. |
| `TA-report.html` | The same standalone report described above. |
| `class-results.csv` | One row per student with code status and a checkmark or cross for each assignment part. |
| `student-overview.csv` | One row per student with run outcomes, completed/incomplete parts, parts to check first, and a status column for each assignment part. |
| `part-checklist.csv` | One row per student and assignment part, with the decision, automatic evidence, criteria, suggested next check, evidence locations/excerpts, and reviewer note. |
| `submission-report.json` | Detailed records, including completion summaries, execution logs, and mock substitution manifests. |

All app downloads include every student, even when the on-screen run filter hides some students. CSV files use UTF-8 with a BOM for spreadsheet compatibility, and potentially executable formula cells are prefixed with an apostrophe.

Each part clearly distinguishes the grader's decision from the automatic evidence search:

| Part status | Meaning for the next TA |
| --- | --- |
| **Complete (reviewed)** | A grader marked this part complete. |
| **Incomplete (reviewed)** | A grader marked this part incomplete; inspect their note and the unmet criteria. |
| **Check: no evidence found** | Search the original submission and attachments; an absent match does not prove an absent answer. |
| **Check: partial evidence** | Some evidence was found; check the missing answer types and every criterion. |
| **Review: evidence found** | Candidate answers were found; confirm that they address every criterion. |
| **Not applicable (reviewed)** | A grader marked the part not applicable. |
| **Not assessed — review needed** | This assignment part has no assessment record, for example in a partial older report. Inspect the submission before deciding. |

The review queue puts marked-incomplete parts and evidence gaps first, followed by remaining candidate answers to confirm. Successful code execution never automatically marks parts complete. No accuracy grades are assigned.

The advanced browser diagnostics panel can also export a TA handoff ZIP from its browser results. Use the main Streamlit downloads to include the latest completion decisions made in that interface. Reports contain student evidence, so share them through your usual course channel; uploaded files and generated reports are not published to GitHub Pages.

## Compatible mock fixtures and their boundaries

In both execution modes, the checker can resolve simple submitted path expressions and literal arguments passed into local reader functions. Unique exact basenames (case-insensitive) reuse supplied files without changing their contents. In mock mode, a sole HTML attachment may also be staged at a requested HTML path as an explicitly unverified input alias. Provided files take precedence and originals remain unchanged.

Synthetic prose can include literal text boundaries, chapter headings and anchor phrases used by submitted readers. These fixture hints are recorded. No expected calculation outputs are copied, assertions suppressed, output files fabricated to satisfy assertions, or student code repaired. Synthetic lexicons have deterministic test weights/labels over available text vocabulary, not real trained annotations. This can exercise analysis code; it cannot validate findings about the actual book. Fixtures, inferred sizing, input aliases and path changes are retained in reports.

The browser adapter additionally supports declared defaults for text, numeric sliders, dropdown/radio/multiselect and checkbox controls, plus display-only tables, tabs and charts. It records the tested values. Other selections, reactive UI interactions and native graph equivalence are not tested. A true `mo.stop` condition still blocks completion; the checker does not bypass guards. Matplotlib uses the real headless Agg backend rather than requiring a browser DOM. `vaderSentiment==3.3.2` is an explicitly supported real dependency.

The advanced browser controls include **Use the supported model-API test double**. When enabled with mock inputs and a submission imports `transformers`, a bundled test double supplies the supported `pipeline("text-generation")` chat request/response interface. A model run-button click is simulated once and recorded. Synthetic replies are hash-based positive/negative/neutral fixtures, not predictions or real AI inference. The fixture validates request types and rejects unsupported API options; invalid caller code can still fail. It never downloads a model or calls an AI service. A report using it is explicitly labeled **Yes — with mock model API**, with a substitution manifest. It does not establish that the actual model can load or that its real outputs work. Disable it to test without this substitute.

No checker can execute a submission without its source, make genuinely broken code succeed honestly, or guarantee every future assignment/package is browser-compatible. Remaining unsupported cases stay visible instead of being marked successful.

### Assignment 8 readability and NLP fixtures

When `readability_tools` is missing, mock execution can supply its reviewed parsing, paragraph grouping, feature-table, measure, chart, sentence-inspection, percentile and regression interfaces. Tokens come from regex tokenization; syllables use a heuristic; dependency trees and POS/dependency labels are deterministic synthetic fixtures. These exercise caller code and data flow, not the original course implementation or trained linguistic model. Paragraph cleaning preserves nonempty short headings such as `BOOK I` by default and unwraps Gutenberg-style underscore emphasis (for example, `_Chapter I_` becomes `Chapter I`); an explicit `min_words` argument still filters short paragraphs. These fixture assumptions are recorded in the mock manifest. Paragraphs remain intact when grouped into chunks. Original document bytes and submitted assertions are preserved.

The browser can also stage narrow API fixtures for missing spaCy/`en_core_web_sm`, `wordfreq`, and `textstat` interfaces. Fixture versions identify themselves as mocks. Known unsupported models/options raise errors. Native mock execution retains installed dependencies. `pronouncing==0.3.0` is an explicitly supported real browser dependency.

The reference fixture contains 500 fabricated CLEAR-shaped rows with synthetic excerpts, metadata and difficulty labels. It is identified separately in the substitution manifest. Existing reference files take precedence. With model-API fixtures enabled, the defined GPT-2 interface returns deterministic synthetic per-word values; no weights, probabilities or model inference run. Each fixture is recorded with its file hash and limitations. These results do not validate scores, linguistic interpretations, human difficulty ratings or accuracy.

For the bundled helper's `fetch_url`, a sole supplied prose document can replace the URL as a recorded, unverified identity assumption. If no supplied prose is available, a deterministic local corpus can stand in for that helper request; the manifest records that no remote download was tested. Multiple candidate documents require an explicit choice. This does not intercept arbitrary networking code. Cleaning preserves original file bytes, normalizes HTML/whitespace in memory, prefers exact boundary markers with a case-insensitive fallback, and honors declared word limits.

The marimo browser adapter supports display-only progress indicators/accordions and numeric input defaults. It propagates exported cell values to notebook helper globals, and handles a leading cell-level `from __future__ import annotations` using a compiler flag scoped to that cell. Misplaced future imports, undefined notebook dependencies, active stop conditions, arbitrary package-install subprocesses and invalid caller code remain visible; they are not skipped to manufacture success.

Paths that submitted code writes (including CSV caches created inside local helper functions) are excluded from automatic input generation when absent. The submitted program computes those outputs itself. A cache actually included in the submission remains available as supplied data.
