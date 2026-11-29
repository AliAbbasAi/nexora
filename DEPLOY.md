# Deploying Jules Intel to Vercel

Jules Intel runs on Vercel as one Python (FastAPI) function. The project already contains everything
Vercel needs, so there is nothing to change in the code. The steps below are all done in the
Vercel and database dashboards in your browser.

> Nothing secret is stored in this repository. Every password and connection string goes into
> Vercel's **Environment Variables** screen only.

## What is in the repository for Vercel

| File | Purpose |
|---|---|
| `pyproject.toml` | Tells Vercel where the app starts (`backend.app.main:app`) and which Python libraries to install |
| `requirements.txt` | The same library list, used by `run.bat` on your own computer |
| `.python-version` | Python 3.12 (the version Jules Intel is tested on) |
| `vercel.json` | 60-second request limit, files to leave out of the upload, and the daily exchange-rate job |
| `.env.example` | The names of the settings below, with no values |

## Step 1 – Create a Postgres database (free)

Vercel does not keep files between requests, so Jules Intel's local database file cannot be used
there. A hosted Postgres database replaces it.

1. In Vercel, open your project, go to **Storage**, then **Create Database**, and choose a Postgres
   provider from the Marketplace, such as **Neon**. Its free plan is enough to start.
2. Connect it to the project. The provider gives you a connection string that starts with
   `postgres://` or `postgresql://`. Treat it like a password.

## Step 2 – Add the environment variables

Go to **Project → Settings → Environment Variables**. Add each variable for **Production** and
tick **Sensitive**.

| Name | Value | Required? |
|---|---|---|
| `NEXORA_DATABASE_URL` | Usually not needed: Jules Intel automatically uses the `DATABASE_URL` or `POSTGRES_URL` variable that the database integration from step 1 creates. Set this only to point at a different database. | A database is required. Without one the app refuses to start, so it never silently loses data. |
| `NEXORA_ACCESS_PASSWORD` | A long passphrase of your choice. Anyone who has it can use Jules Intel. | Strongly recommended. Without it the site is public. |
| `CRON_SECRET` | A random string of at least 16 characters (letters and digits) | Yes, for the daily exchange-rate refresh |
| `NEXORA_SECRET_KEY` | A random string of at least 32 characters | Optional. Signs sign-in sessions. If it is not set, the password is used. |

To generate random values, a password manager's "generate password" button works well. Never
paste these values into chat, email, GitHub or a document.

## Step 3 – Import the GitHub repository

1. In Vercel, click **Add New… → Project** and import `AliAbbasAi/nexora`. You will need to allow
   Vercel access to that one repository.
2. Leave the framework preset and build settings as detected. Vercel reads `pyproject.toml`.
3. Click **Deploy**. The first start downloads three years of ECB exchange rates into your new
   database, which takes a few seconds.

## Step 4 – Check it

1. Open the site address. You should see the Jules Intel sign-in page. Enter your `NEXORA_ACCESS_PASSWORD`.
2. The database starts empty. Go to **Data Sources** and either load the demo data or import your
   CSV files.
3. Exchange rates refresh automatically every weekday at about 17:00 UTC. On the free plan the
   exact time can vary within that hour. The job only runs on the production deployment.

## How it is protected

* **Sign-in.** Every page and API call needs a sign-in when `NEXORA_ACCESS_PASSWORD` is set. Sessions
  last 12 hours and use secure, HTTP-only cookies. Wrong passwords are slowed down.
* **Scheduled job.** The exchange-rate job only accepts Vercel's own request, which carries `CRON_SECRET`.
  It refuses every request if `CRON_SECRET` is not set.
* **Your own computer.** Running locally with `run.bat` is unchanged. There is no sign-in, and data
  stays in `data/nexora.db`.

## Good to know

* **Changing the password** in Vercel signs everyone out at the next deployment. Redeploy after you
  change any environment variable.
* **Size.** The Python libraries come to about 340 MB, within Vercel's 500 MB limit for Python functions.
* **Cold starts.** After a quiet period, the first request can take a few seconds while Vercel starts
  the function and loads the libraries.
* **One shared password.** All users share one password. Separate accounts for each person would be
  a later upgrade.
