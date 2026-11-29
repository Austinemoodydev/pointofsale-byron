# DukaOS POS

DukaOS is a retail point of sale and business management application. This guide helps Byron clone the repository and run it locally on Windows for development.

## 1. Install prerequisites

Install these tools first:

- Git for Windows
- Python 3.13 (make sure the Python launcher `py` is installed)
- Node.js 24 LTS, which includes npm
- MySQL Server 8.4
- Redis 7 (optional for opening the app; required for background jobs such as scheduled reports and payment tasks)

## 2. Clone the repository

Open PowerShell and run:

```powershell
git clone https://github.com/Austinemoodydev/pointofsale-byron.git
cd pointofsale-byron
```

GitHub may ask you to sign in. Accept the collaborator invitation first if you need write access; public read access is enough to clone.

## 3. Create a MySQL database

Connect to MySQL as an administrator and run the following SQL. Replace the example password with a strong local password:

```sql
CREATE DATABASE dukaos CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'dukaos'@'localhost' IDENTIFIED BY 'choose-a-local-password';
GRANT ALL PRIVILEGES ON dukaos.* TO 'dukaos'@'localhost';
FLUSH PRIVILEGES;
```

## 4. Configure the backend

In the project folder, create a local `.env` file. It is ignored by Git and must not be committed:

```powershell
@'
DJANGO_SETTINGS_MODULE=config.settings
SECRET_KEY=replace-with-a-long-random-local-secret
DEBUG=True
ALLOWED_HOSTS=127.0.0.1,localhost
DB_NAME=dukaos
DB_USER=dukaos
DB_PASSWORD=choose-a-local-password
DB_HOST=127.0.0.1
DB_PORT=3306
DB_CONN_MAX_AGE=0
DUKAOS_ENCRYPTION_KEY=
'@ | Set-Content .env
```

Use the same MySQL password that you set above. Generate a Django secret locally instead of sharing one:

```powershell
py -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Copy the printed value into `SECRET_KEY` in `.env`.

Create a Python environment, install backend dependencies, and apply migrations:

```powershell
py -3.13 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
```

If PowerShell blocks environment activation, run this once in the same window, then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Start the backend in this PowerShell window:

```powershell
python manage.py runserver
```

The API runs at `http://127.0.0.1:8000/`.

## 5. Start the frontend

Open a second PowerShell window, change into the cloned project folder, and run:

```powershell
cd frontend
npm ci
npm run dev
```

Open the frontend URL printed by Vite, usually `http://localhost:5173/`, and sign in with the superuser or another account created in the app.

The frontend defaults to the local API at `http://127.0.0.1:8000/api/v1`. To use another API URL, set `VITE_API_BASE_URL` before starting the frontend.

## 6. Optional: run background workers

Start Redis, then open separate PowerShell windows in the project folder with the Python environment activated:

```powershell
celery -A config worker --loglevel=INFO
```

```powershell
celery -A config beat --loglevel=INFO
```

## Troubleshooting

- **MySQL connection refused:** Confirm the MySQL service is running and that the database name, username, password, host, and port in `.env` match your local setup.
- **`mysqlclient` installation fails on Windows:** Use 64-bit Python 3.13 and install the Microsoft C++ Build Tools, then retry `pip install -r requirements.txt`.
- **Frontend cannot reach the API:** Keep Django running on port 8000 and check that the browser is using the default API URL above.
- **Port already in use:** Stop the other process using the port, or start Django with `python manage.py runserver 8001` and set `VITE_API_BASE_URL=http://127.0.0.1:8001/api/v1` for the frontend.

## Production

These instructions are for local development only. Production deployment requires the separate configuration and operational steps in [PRODUCTION.md](PRODUCTION.md) and [KENYA_LAUNCH_CHECKLIST.md](KENYA_LAUNCH_CHECKLIST.md). Do not use local development credentials for a live deployment.
