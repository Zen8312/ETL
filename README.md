# 📚 SKWELA (Wela) — Student Data Processing & ETL System
> **Developer / Lead Author:** **Zino**  
> **GitHub Repository:** [https://github.com/Zen8312/ETL](https://github.com/Zen8312/ETL)  
> *Copyright © 2026 Zino. All rights reserved.*

Welcome to **SKWELA**, an automated, mobile-responsive student data processing and ETL web application (built with **Python Flask + HTML/CSS/JS** by **Zino**) designed to clean, standardize, convert, and match academic records (subjects, grades, Form XIX promotional lists, and student ID numbers) quickly and accurately.

Whether you have technical experience or are completely **new to IT**, this guide will walk you through setting up and using the system step by step.

---

## 📑 Table of Contents

- [🌟 What Does This System Do? (Overview)](#-what-does-this-system-do-overview)
- [🛠️ First-Time Setup & Installation (Step-by-Step)](#️-first-time-setup--installation-step-by-step)
  - [Step 1: Install Python (Required Before Using `pip`)](#step-1-install-python-required-before-using-pip)
  - [Step 2: Open the Project Folder in Terminal](#step-2-open-the-project-folder-in-terminal)
  - [Step 3: Create and Activate a Virtual Environment (`.venv`)](#step-3-create-and-activate-a-virtual-environment-venv)
  - [Step 4: Install the Required Software Packages (`pip`)](#step-4-install-the-required-software-packages-pip)
- [🚀 How to Start the Application](#-how-to-start-the-application)
- [📖 User Guide: How to Use SKWELA](#-user-guide-how-to-use-skwela)
  - [1. Logging In & Updating Your Nickname 🔐](#1-logging-in--updating-your-nickname-)
  - [2. Uploading Files & Using the Unified File Manager 📁](#2-uploading-files--using-the-unified-file-manager-)
  - [3. Using the Subject Matcher 📚](#3-using-the-subject-matcher-)
  - [4. Using the XIX CSV Converter 📜](#4-using-the-xix-csv-converter-)
  - [5. Downloading & Managing Past Results 📥](#5-downloading--managing-past-results-)
  - [6. Customizing Your Profile, Status & Animations ✨](#6-customizing-your-profile-status--animations-)
  - [7. System Paper Trail & Audit Logs (Admin) 🛡️](#7-system-paper-trail--audit-logs-admin-️)
  - [8. Built-In GitHub Auto-Updater 🔄](#8-built-in-github-auto-updater-)
- [🗂️ Important Folders to Know](#️-important-folders-to-know)
- [💻 Complete Project Folder Structure (For Developers / IT)](#-complete-project-folder-structure-for-developers--it)
- [🛠️ Fixing Yellow Warnings in VS Code ("Import could not be resolved")](#️-fixing-yellow-warnings-in-vs-code-import-could-not-be-resolved)
- [❓ Troubleshooting (Common Questions)](#-troubleshooting-common-questions)
- [👨‍💻 Developer & Authorship](#-developer--authorship)

---

## 🌟 What Does This System Do? (Overview)

In school records, subject codes and student information often come in slightly different formats across different files or school years (for example, `PE-1` vs. `PE 1`, missing student IDs, or multi-sheet *Form XIX* Excel promotional lists). Doing this cleanup by hand takes hours.

**SKWELA automates this work in a few clicks:**
1. **Subject Matcher ETL:** Reads student grade files (`.csv`, `.xls`, `.xlsx`, `.xlsm`), standardizes subject codes against official curriculum prospectus files, matches student ID numbers, and consolidates matched records (`AVERAGE` and `FINAL`) separately from unmatched ones.
2. **XIX CSV Converter:** Extracts student grades from *Form XIX* cell-based Excel promotional lists and grade sheets (including multi-sheet `.xls`/`.xlsx` workbooks) and converts them into clean, standardized CSV tables.
3. **Upload File & Unified System File Manager:** Lets you upload individual CSV/Excel files (with automatic School Year, Semester, Department, and Specialization detection from the filename or workbook contents), extract `.zip` archives, manage **Subject Reference** and **ID Reference** files, and browse/preview/download/delete any file across the entire system.
4. **Downloads & History:** Keeps every user's processed sessions organized in their own isolated workspace so you can preview tables, read reports, delete individual files or sessions, or download everything as a `.zip` file anytime.
5. **System Paper Trail & GitHub Auto-Updater:** Tracks all system activity in an immutable SQLite audit log (accessible to the Admin) and automatically checks `https://github.com/Zen8312/ETL` in the background for new system updates.

---

## 🛠️ First-Time Setup & Installation (Step-by-Step)

You only need to do this setup **once** on your computer.

### Step 1: Install Python (Required Before Using `pip`)
> **Why do I need Python first?**  
> The SKWELA app is written in the **Python** language, and **`pip`** is Python's built-in downloader tool. You **must** install Python first—otherwise your computer will not recognize `python` or `pip` commands.

1. Press the **Windows Key**, type **PowerShell** (or **Command Prompt**), and press **Enter**.
2. Check if Python is already installed by typing:
   ```powershell
   python --version
   ```
3. **If you see `Python 3.x.x`**, skip to **Step 2**!
4. **If you get an error or don't have Python installed:**
   - Go to [python.org/downloads](https://www.python.org/downloads/) and click the yellow **"Download Python"** button.
   - Open the downloaded installer.
   - ⚠️ **VERY IMPORTANT:** At the very bottom of the first window, **check the box that says `Add python.exe to PATH`** before clicking **"Install Now"**.
   - Once finished, **close your PowerShell window and open a new one** so Windows recognizes Python.

### Step 2: Open the Project Folder in Terminal
1. Open the `Wela` folder on your computer (for example, `C:\Users\user\Documents\Wela`).
2. Right-click inside an empty space in the folder and select **"Open in Terminal"** (or in PowerShell, type `cd C:\Users\user\Documents\Wela` and press **Enter**).

### Step 3: Create and Activate a Virtual Environment (`.venv`)
> **What is a Virtual Environment (`.venv`)?**  
> Think of it as a clean, private toolbox inside the main `Wela` folder just for this project. It keeps all of SKWELA's packages (for both `frontend` and `backend`) neatly stored inside `Wela\.venv` so they never clash with other programs on your computer.

1. Make sure your terminal is inside the main `Wela` root folder (`C:\Users\user\Documents\Wela`).
2. Create the `.venv` folder by running:
   ```powershell
   python -m venv .venv
   ```
3. Activate the virtual environment by running:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```
   *(Once activated, you will see **`(.venv)`** in green at the very beginning of your terminal line!)*
   > ⚠️ **Got a red error saying `"running scripts is disabled on this system"`?**  
   > Windows PowerShell blocks scripts by default on new computers. Run this one-time command to allow local scripts, type `Y` if asked, and then run `.\.venv\Scripts\Activate.ps1` again:
   > ```powershell
   > Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
   > ```

### Step 4: Install the Required Software Packages (`pip`)
With your `(.venv)` active, copy and paste the following command into your terminal window and press **Enter**:

```powershell
python -m pip install -r requirements.txt
```
> **💡 Tip (Why `python -m pip` instead of just `pip`?):**  
> Typing `pip install ...` directly sometimes causes a *"`pip` is not recognized"* error on Windows. Using **`python -m pip`** tells Python to run its built-in `pip` tool directly inside your `.venv`, which prevents that error!

---

## 🚀 How to Start the Application

Whenever you want to use SKWELA:

1. Open your terminal inside the `Wela` folder (`C:\Users\user\Documents\Wela`).
2. Activate your virtual environment (if you don't already see `(.venv)` at the start of the line):
   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```
3. Start the Flask web app by typing this command and pressing **Enter**:
   ```powershell
   python app.py
   ```
4. You will see a **Vite-style interactive terminal menu** showing both your **Local** link and your **Network (LAN)** link:
   - Press **`o`** in the terminal to immediately open **`http://127.0.0.1:5000`** in your browser.
   - Press **`r`** in the terminal to reload Python modules and restart the HTTP server (the server also automatically watches `.py` files and hot-reloads on changes).
   - Press **`u`** to display the Local and LAN URLs, **`c`** to clear the console, or **`q`** to quit.
   - **LAN Sharing & Isolated Sessions:** Other computers or mobile devices on the same Wi-Fi/LAN can open the **`Network: http://<YOUR_LAN_IP>:5000/`** link. Every device gets its own isolated login session.

---

## 📖 User Guide: How to Use SKWELA

### 1. Logging In & Updating Your Nickname 🔐
When the page opens at `http://127.0.0.1:5000`, enter your registered **Nickname** and click **Launch Sign In**.
- Regular user credentials are managed by `User` & `UserRepository` in `backend/core/user_model.py` (backed by SQLite `backend/data/raw/auth/users.db`).
- **Admin Authentication:** The System Administrator (**Zino** — Ohzen Kempt Ortega) is cryptographically hashed (salted SHA-256) and embedded directly in the backend rather than stored in the database.
- **Default Registered Team Accounts:**
  - `Ken` — Ken Noynay
  - `Angela` — Angela Lepiten
  - `Rendyll` — Rendyll Ryan Cabardo
  - `Loyd` — John Loyd Codilla
- **Updating Your Nickname:**
  - On the Login Portal, switch to the **UPDATE NICKNAME** tab and enter your **Current Nickname**. Once your existing credential is verified, the **New Nickname** input unlocks so you can save a new login nickname.
  - While signed in, you can also update your nickname and profile details anytime via **Update profile** in the top-right account menu.

---

### 2. Uploading Files & Using the Unified File Manager 📁
Click **UPLOAD FILE** in the left sidebar to manage all system files across 6 tabs:
1. **Upload Files:** Attach `.csv`, `.xls`, `.xlsx`, or `.xlsm` files. The form automatically detects and populates **School Year**, **Semester**, **Department**, and **Specialization** from the filename and workbook sheets/headers (and highlights any missing required field).
2. **Upload ZIP:** Upload a `.zip` archive (`School Year / Semester / Department / Specialization / *.(csv|xls|xlsx)`).
3. **View Structure:** View file counts per School Year, delete an entire School Year folder, or drill down by Semester/Department/Specialization to delete specific folders or individual uploaded files.
4. **ID Reference CSV:** Upload, replace, rename, or delete student ID reference CSV files in `ID_NUMBER/` (while automatically protecting `College Enrollees.csv`).
5. **Subject Reference:** Upload missing curriculum prospectus files (`.csv`, `.xls`, `.xlsx`) into `SUBJECT/`, or replace, rename, and delete existing subject references.
6. **File Manager:** A unified data browser displaying all **Raw School Year Files**, **Subject References**, **ID Reference CSVs**, **Processed Outputs**, and **Customer Files** with live search, category filtering, 10-row table **Preview**, **Download**, and **Delete**.

---

### 3. Using the Subject Matcher 📚
Use this for flat CSV/Excel tables that have standard column headers (like `Subject Name`, `Quarter`, `First Name`, `Last Name`, and `ID`).

1. Click **SUBJECT MATCHER** in the left sidebar.
2. **Step 1 — File Selection:** Choose the **School Year** (and optionally narrow down by Semester, Department, or Specialization), keep **Apply Student ID Matching** checked if needed, and click **Next →**.
3. **Step 2 — Processing Options:** Choose **Bulk Process (All Files)** or pick specific files, leave **Auto-detect reference files by course** checked (or select a Subject Reference manually), confirm the **Student ID Reference File**, and click **Next →**.
4. **Step 3 — Summary & Run:** Review your configuration and click **Start Processing**. A results modal will display match statistics, list any unmatched subjects, and provide one-click **Download Report** and **Download All Files (ZIP)** buttons.

---

### 4. Using the XIX CSV Converter 📜
Use this for **Form XIX Excel promotional lists and grade sheets** (`.xls`, `.xlsx`, `.csv`) where a student's name and ID are placed in header cells above their stacked subjects.

1. Click **XIX CSV Converter** in the left sidebar.
2. Select the **School Year**, **Semester**, **Department**, and **Course**.
3. Leave **Auto-detect Subject reference** checked (or uncheck it to pick a reference file manually).
4. Click **Run XIX CSV Converter**.
5. When finished, a pop-up summary will appear allowing you to review extracted student/row counts, inspect any unmatched subjects, and download the converted CSV files as a `.zip`.

---

### 5. Downloading & Managing Past Results 📥
1. Click **DOWNLOADS** in the left sidebar.
2. Select any past processing session from the left **Processing Sessions** list.
3. From the session details card on the right, you can:
   - **Files tab:** Preview the first 10 rows of any file (`Preview`), download individual files (`Download`), delete individual output files (`Delete`), or download the entire session as a `.zip`.
   - **Report tab:** Read or download the detailed `processing_report.txt`.
   - **Delete Session:** Permanently delete a session using the top-right **Delete Session** button or the **Actions** tab.

---

### 6. Customizing Your Profile, Status & Animations ✨
- **Discord-Style Custom Status Bubble:** On the **System Dashboard**, click your floating thought-bubble status pill (or click your status row in the top-right account menu) to open the **Edit Custom Status** modal.
  - Pick from 24 built-in status emojis, update your motto, and choose a **Status Bubble Animation Effect** (`⚔️ Samurai Slash (Katana Shine)`, `✨ Crystal Shimmer Sweep`, `🔥 Crimson Ember Pulse`, `⚡ Cyber Neon Aura`, `💭 Floating Thought Bubble`, or `🚫 Off`).
- **Full Profile Update:** Click your profile in the top-right navbar and select **Update profile** to edit your **Nickname**, **First Name**, **Last Name**, **Course**, **School**, and **Custom Status**.

---

### 7. System Paper Trail & Audit Logs (Admin) 🛡️
- Available exclusively to **Admin Zino** via **PAPER TRAIL** in the left sidebar (and the **Recent System Paper Trail** widget on the Dashboard).
- Automatically logs every sign-in, failed login attempt, logout, nickname/profile update, Subject Matcher run, XIX CSV Converter run, file upload, reference modification, file download, session deletion, and GitHub update—complete with timestamps, user details, status badges, client IP addresses, live search/category filters, and one-click **Export CSV**.

---

### 8. Built-In GitHub Auto-Updater 🔄
- SKWELA includes a background GitHub watcher thread (`backend/core/auto_updater.py`) that periodically checks `https://github.com/Zen8312/ETL` for new commits without requiring Redis or Celery.
- When a new update is pushed to GitHub, users are prompted with a **System Update Manager** modal showing the current vs. latest commit hash and incoming changelog, with options to **Update Now** (featuring a full-screen pulsing logo loading state and automatic reload) or **Ignore for Now**.
- You can also check manually anytime via **Check for Updates** in the top-right account dropdown menu.

---

## 🗂️ Important Folders to Know

*(Note: All `.csv`, `.xls`, `.xlsx`, `.xlsm`, and `.db` files inside `backend/data/` are ignored by `.gitignore` so private student records are never uploaded to GitHub.)*

| Folder Path | What Goes Inside |
| :--- | :--- |
| `backend/core/user_model.py` (`users.db`) | Python `User`, `UserRepository` & `AuditLogRepository` models and SQLite store for authentication and paper trail logs. |
| `backend/data/raw/references/SUBJECT/` | Official curriculum/prospectus files (`.xlsx`, `.xls`, or `.csv`) used to match subject codes and descriptions. |
| `backend/data/raw/references/ID_NUMBER/` | Master student enrollment lists (e.g., `College Enrollees.csv`) used to match CRMC IDs to official Student IDs. |
| `backend/data/raw/school_years/` | Raw school year folders (`SY YYYY-YYYY / Semester / Department / ...`) waiting to be processed. |
| `backend/data/processed/<your_nickname>/` | Output folder where all your cleaned CSV files and reports are saved. |

---

## 💻 Complete Project Folder Structure (For Developers / IT)

```text
└── 📁Wela
    ├── 📁.venv                             # Project virtual environment (ignored by Git)
    ├── .gitignore                          # Excludes CSV/Excel data, SQLite DBs, and .venv from Git
    ├── app.py                              # Main Flask web server & hot-reload CLI entry point
    ├── README.md                           # Project guide and documentation
    ├── requirements.txt                    # Python package dependencies
    ├── 📁backend
    │   ├── __init__.py
    │   ├── main_etl.py                     # Command-line (CLI) ETL entry point
    │   ├── 📁config
    │   │   ├── __init__.py
    │   │   └── paths.py                    # Centralized directory path configuration
    │   ├── 📁core
    │   │   ├── __init__.py
    │   │   ├── auto_updater.py             # Native background GitHub auto-updater worker
    │   │   ├── data_cleaner.py             # Name parsing, grade & unit formatting
    │   │   ├── file_scanner.py             # School year folder/file discovery (.csv/.xls/.xlsx)
    │   │   ├── student_id_matcher.py       # CRMC ID to Student ID matching engine
    │   │   ├── subject_normalizer.py       # Subject code normalization & fuzzy matching
    │   │   └── user_model.py               # User, Hashed Admin & AuditLogRepository (SQLite)
    │   ├── 📁data                          # Local data folders (kept via .gitkeep, CSV/XLS ignored)
    │   │   ├── 📁processed                 # Output folders grouped by user nickname
    │   │   └── 📁raw
    │   │       ├── 📁auth                  # users.db SQLite authentication & audit store
    │   │       ├── 📁customer              # Customer reference folder
    │   │       ├── 📁references            # SUBJECT and ID_NUMBER reference files
    │   │       └── 📁school_years          # Uploaded school year raw data
    │   └── 📁etl
    │       ├── __init__.py
    │       ├── legacy_etl.py               # XIX CSV Converter multi-sheet Excel extraction pipeline
    │       ├── quick_process.py            # Scriptable helper for quick batch runs
    │       ├── selection_interface.py      # Interactive CLI prompt interface
    │       ├── subject_matcher_etl.py      # Standard Subject & Student ID ETL pipeline
    │       └── 📁processors
    │           ├── __init__.py
    │           ├── file_processor.py       # Multi-encoding CSV & multi-sheet Excel reader
    │           └── report_generator.py     # Summary text report builder
    └── 📁frontend
        ├── __init__.py
        ├── main.py                         # Flask routes, session auth & REST API endpoints
        ├── 📁static
        │   ├── 📁css
        │   │   └── style.css               # Monochrome Dark responsive UI & animation stylesheet
        │   └── 📁images
        │       ├── dota_logo.png           # Official SKWELA / Notice emblem & loader logo
        │       ├── dota_logo.jpeg          # Legacy notice artwork
        │       └── Hmm.jpeg                # Full-bleed system notice modal image
        └── 📁templates
            ├── base.html                   # Responsive app shell, drawer, account menu & modals
            ├── login.html                  # Nickname sign-in & live nickname update portal
            ├── dashboard.html              # System dashboard, Discord status bubble & admin feed
            ├── subject_matcher.html        # 3-step Subject Matcher ETL wizard & modals
            ├── legacy_matcher.html         # XIX CSV Converter interface & modal
            ├── upload.html                 # 6-tab Uploader, Reference Manager & File Manager
            ├── downloads.html              # Session history, table previewer, deletion & ZIP downloads
            └── logs.html                   # Admin System Paper Trail & Audit Logs viewer
```

---

## 🛠️ Fixing Yellow Warnings in VS Code ("Import could not be resolved")

If you open the project in **VS Code** (or **Antigravity**) and see **yellow squiggly lines** under `import flask` or `import pandas as pd` in the **Problems** tab:

### Why This Happens
Your code editor is currently looking at your computer's **Global/System Python** instead of the project's **`.venv` Virtual Environment** where your packages (`flask`, `pandas`, `openpyxl`, `xlrd`) are installed.

### How to Locate & Select the Right Python Interpreter
1. Open the project folder (`Wela`) in your editor.
2. Make sure you have already created `.venv` and installed the packages (**Steps 3 & 4** above).
3. Press **`Ctrl + Shift + P`** on your keyboard to open the **Command Palette** at the top of the screen.
4. Type:
   ```text
   Python: Select Interpreter
   ```
   and click on it.
5. From the list that drops down, select the one that says **`('.venv': venv)`** or points to:
   ```text
   .\.venv\Scripts\python.exe
   ```
   *(If you don't see `.venv` in the list, click **"+ Enter interpreter path..."** -> **"Find..."** and browse to `Wela\.venv\Scripts\python.exe`.)*

Once selected, the yellow warnings in the **Problems** tab will disappear automatically!

---

## ❓ Troubleshooting (Common Questions)

- **`Activate.ps1 cannot be loaded because running scripts is disabled on this system` (when activating `.venv`)**
  - **How to fix it:** Run this command once in PowerShell, then activate `.venv` again:
    ```powershell
    Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
    .\.venv\Scripts\Activate.ps1
    ```
- **`ModuleNotFoundError: No module named 'flask'` (or `pandas`) when running `python app.py`**
  - **How to fix it:** Activate `.venv` (`.\.venv\Scripts\Activate.ps1`) and run `python -m pip install -r requirements.txt`.
- **"No school years found in the data directory"**
  - Go to **UPLOAD FILE** in the sidebar and upload your CSV/Excel files or a ZIP archive first.
- **"Some subjects are showing up as Unmatched"**
  - Upload any missing curriculum file in **UPLOAD FILE → Subject Reference**, or check `processing_report.txt` in **DOWNLOADS** to see which subject codes failed to match.

---

## 👨‍💻 Developer & Authorship

- **Developer / Architect:** **Zino**
- **System:** SKWELA (Wela) — Student Data Processing & ETL System
- **Notice:** All source code, ETL pipelines, and UI components in this repository are authored by **Zino**. Unauthorized removal of authorship headers is prohibited.
