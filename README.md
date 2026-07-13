# 📚 Study & Habit Tracker System

A complete productivity system consisting of a **Desktop GUI** and a **WhatsApp Bot**, both sharing a centralized **Cloud PostgreSQL** database (Supabase).

---

## 🏗️ Architecture

```
┌─────────────────────┐        ┌──────────────────────┐
│   Desktop App       │        │   WhatsApp Bot       │
│   (CustomTkinter)   │        │   (Flask + Meta API) │
│                     │        │                      │
│  ┌───────────────┐  │        │  ┌────────────────┐  │
│  │ Dashboard     │  │        │  │ Webhook        │  │
│  │ Manage Tasks  │  │        │  │ State Machine  │  │
│  │ Daily View    │  │        │  │ Scheduler      │  │
│  └───────────────┘  │        │  └────────────────┘  │
└─────────┬───────────┘        └──────────┬───────────┘
          │                               │
          └───────────┬───────────────────┘
                      │
              ┌───────▼────────┐
              │  Supabase      │
              │  PostgreSQL    │
              │  (Cloud DB)    │
              └────────────────┘
```

---

## 📁 Project Structure

```
study-habit-tracker/
├── .env                      # Your credentials (git-ignored)
├── .env.example              # Template
├── .gitignore
├── requirements.txt
├── README.md
│
├── database/
│   ├── __init__.py
│   ├── connection.py         # Connection pool (singleton)
│   └── db_setup.py           # Schema + seed data
│
├── desktop/
│   ├── __init__.py
│   ├── app.py                # GUI entry point
│   ├── components/
│   │   ├── __init__.py
│   │   ├── dashboard.py      # Streak, progress, stats
│   │   ├── manage_tasks.py   # CRUD for tasks
│   │   └── daily_view.py     # Toggle task status
│   └── utils/
│       ├── __init__.py
│       └── helpers.py        # Shared logic
│
├── bot/
│   ├── __init__.py
│   ├── bot.py                # Flask webhook + scheduler
│   └── state_machine.py      # Conversation state
│
└── scripts/
    └── build_exe.bat         # PyInstaller build
```

---

## 🚀 Setup Instructions

### Step 1: Prerequisites
- **Python 3.10+** installed
- **Git** installed
- A **Supabase** account (free tier): https://supabase.com
- A **Meta Developer** account: https://developers.facebook.com

### Step 2: Clone & Install

```bash
cd "develop project"
cd study-habit-tracker

# Create virtual environment
python -m venv venv
venv\Scripts\activate      # Windows
# source venv/bin/activate  # macOS/Linux

# Install dependencies
pip install -r requirements.txt
```

### Step 3: Configure Supabase

1. Go to https://supabase.com and create a new project.
2. Click **Connect** at the top of your project dashboard.
3. Copy the connection parameters (host, port, user, password).
4. Create your `.env` file:

```bash
copy .env.example .env
```

5. Fill in your actual credentials in `.env`:

```env
DB_HOST=aws-0-eu-central-1.pooler.supabase.com
DB_PORT=5432
DB_NAME=postgres
DB_USER=postgres.your-project-ref
DB_PASSWORD=your-actual-password
```

### Step 4: Initialize the Database

```bash
python -m database.db_setup
```

Expected output:
```
🔧 Study & Habit Tracker — Database Setup

Step 1/4: Connecting to database…
  ✅ Connected successfully.

Step 2/4: Creating tables…
  ✅ All tables ready.

Step 3/4: Seeding default tasks…
  ✅ Seed data inserted.

Step 4/4: Verifying setup…
  =======================================================
    DATABASE VERIFICATION
  =======================================================
    Total tasks in tasks_list: 6
  -------------------------------------------------------
    ID   Task Name            Category        Active
  -------------------------------------------------------
    1    Nicos Weg            German          ✅
    2    Shehata Deutsch      German          ✅
    3    Busuu/Anki           German          ✅
    4    Python Course        Data Science    ✅
    5    Python Practice      Data Science    ✅
    6    SQL                  Data Science    ✅
  =======================================================

🎉 Database setup complete! You're ready to go.
```

### Step 5: Launch the Desktop App

```bash
python -m desktop.app
```

---

## 🤖 WhatsApp Bot Setup (Meta Cloud API)

### Step 1: Configure Meta WhatsApp Cloud API

1. Go to https://developers.facebook.com and create an app (type: **Business**).
2. Add the **WhatsApp** product to your app.
3. In the WhatsApp section, go to **API Setup**.
4. Note your:
   - **Temporary Access Token** (or generate a permanent one)
   - **Phone Number ID** (shown under the test phone number)
5. Add a recipient phone number under **To** and verify it.

6. Add these to your `.env`:

```env
META_ACCESS_TOKEN=EAAxxxxxxxxxxxxxxxxxxxxxxxxx
META_PHONE_NUMBER_ID=1206794445849972
YOUR_WHATSAPP_NUMBER=201010737810
META_VERIFY_TOKEN=kemet_token
```

### Step 2: Run the Bot Locally

```bash
python -m bot.bot
```

### Step 3: Expose with ngrok (for local testing)

In a **separate terminal**:

```bash
ngrok http 5000
```

Copy the HTTPS URL (e.g., `https://abc123.ngrok.io`).

### Step 4: Set the Meta Webhook URL

1. In your Meta App Dashboard, go to **WhatsApp > Configuration**.
2. Click **Edit** under Webhook.
3. Set **Callback URL** to:
   ```
   https://abc123.ngrok.io/webhook
   ```
4. Set **Verify Token** to: `kemet_token`
5. Click **Verify and Save**.
6. Subscribe to the **messages** webhook field.

### Step 5: Test Manually

```bash
# Trigger the daily check-in immediately (without waiting for 10 PM)
curl -X POST http://localhost:5000/trigger
```

Or send any message to the bot from WhatsApp to test.

---

## 🌐 Deploying to PythonAnywhere

### Flask App

1. Create a free account at https://www.pythonanywhere.com
2. Upload all project files to `/home/yourusername/study-habit-tracker/`
3. Create a `.env` file with your credentials
4. Go to **Web** tab > **Add a new web app**
5. Choose **Flask** and set the source code path
6. Edit the **WSGI configuration file**:

```python
import sys
sys.path.insert(0, '/home/yourusername/study-habit-tracker')

from bot.bot import app as application
```

7. Set the webhook URL in Meta App Dashboard to:
   ```
   https://yourusername.pythonanywhere.com/webhook
   ```

### Scheduled Task (10 PM Trigger)

Since PythonAnywhere free tier doesn't support always-on processes,
use a **Scheduled Task** instead of APScheduler:

1. Go to **Tasks** tab
2. Add a new task at `22:00 UTC+3` (or the equivalent UTC time):
   ```bash
   cd /home/yourusername/study-habit-tracker && /home/yourusername/.virtualenvs/myenv/bin/python -c "from bot.bot import trigger_daily_checkin; trigger_daily_checkin()"
   ```

---

## 📦 Building the .exe

```bash
# Install PyInstaller
pip install pyinstaller

# Run the build script
scripts\build_exe.bat
```

The output will be at `dist/StudyTracker.exe`.

> **Note:** Place your `.env` file in the same folder as `StudyTracker.exe` when distributing.

---

## 📊 How Streaks Work

- Each day, the system checks how many of your active tasks you completed.
- If you complete **80% or more** of your tasks, your **streak increments**.
- If you fall below 80%, the **streak resets to 0**.
- The streak is calculated and stored in the `streak_data` table.
- Both the Desktop app and WhatsApp bot can trigger streak recalculation.

---

## 🛡️ Error Handling

| Scenario | Behavior |
|----------|----------|
| Database unreachable | 3 retries with exponential backoff, then error dialog |
| Invalid WhatsApp input | Bot re-prompts with clear instructions |
| Network timeout | Connection pool recreates failed connections |
| Duplicate daily entries | `ON CONFLICT DO NOTHING` prevents duplicates |
| Server restart | Bot sessions persist in database, conversation resumes |

---

## 📝 License

This project is for personal use. Feel free to modify and extend it.
