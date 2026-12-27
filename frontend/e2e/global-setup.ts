/**
 * Playwright global setup hook that provisions the disposable 'portfolio_e2e_isolated' PostgreSQL DB.
 * Runs Alembic migrations, seeds reference data, and starts an isolated backend on port 8000.
 */
import { execFileSync, spawn } from 'child_process';
import fs from 'fs';
import http from 'http';
import os from 'os';
import path from 'path';

const APP_ROOT = path.resolve(__dirname, '..', '..');
const E2E_DB_NAME = 'portfolio_e2e_isolated';
const PID_FILE = path.join(os.tmpdir(), 'lucid_e2e_uvicorn.pid');
const LOG_FILE = path.join(os.tmpdir(), 'lucid_e2e_backend.log');

/** Parses key-value entries from a local .env file, ignoring comments and stripping surrounding quotes. */
function readDotenv(dotenvPath: string): Record<string, string> {
  const out: Record<string, string> = {};
  if (!fs.existsSync(dotenvPath)) return out;
  const lines = fs.readFileSync(dotenvPath, 'utf-8').split(/\r?\n/);
  for (const raw of lines) {
    const line = raw.trim();
    if (!line || line.startsWith('#') || !line.includes('=')) continue;
    const eq = line.indexOf('=');
    const k = line.slice(0, eq).trim();
    let v = line.slice(eq + 1).trim();
    if (
      (v.startsWith('"') && v.endsWith('"') && v.length >= 2) ||
      (v.startsWith("'") && v.endsWith("'") && v.length >= 2)
    ) {
      v = v.slice(1, -1);
    }
    out[k] = v;
  }
  return out;
}

/** Resolves the project virtual environment Python executable across POSIX and Windows layouts. */
function resolveVenvPython(): string {
  const posixPy = path.join(APP_ROOT, '.venv', 'bin', 'python');
  if (fs.existsSync(posixPy)) return posixPy;
  const winPy = path.join(APP_ROOT, '.venv', 'Scripts', 'python.exe');
  if (fs.existsSync(winPy)) return winPy;
  return 'python3';
}

/** Probes whether an HTTP server is already listening on the given local host and port. */
function isPortListening(port: number, host = '127.0.0.1'): Promise<boolean> {
  return new Promise((resolve) => {
    const req = http.get({ host, port, path: '/api/health', timeout: 1000 }, () => {
      resolve(true);
    });
    req.on('error', () => resolve(false));
    req.on('timeout', () => {
      req.destroy();
      resolve(false);
    });
  });
}

/** Polls the backend health endpoint until it returns HTTP 200 or throws after timeoutMs. */
async function waitForHealth(url: string, timeoutMs = 45000): Promise<void> {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    const ok = await new Promise<boolean>((resolve) => {
      const req = http.get(url, (res) => resolve(res.statusCode === 200));
      req.on('error', () => resolve(false));
    });
    if (ok) return;
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`Timed out waiting for isolated E2E backend at ${url}`);
}

/** Recreates the isolated E2E database, applies migrations and seeds, and spawns a test Uvicorn process. */
export default async function globalSetup(): Promise<void> {
  if (process.env.PLAYWRIGHT_USE_EXTERNAL_E2E_BACKEND === '1') {
    return;
  }

  const dotenv = readDotenv(path.join(APP_ROOT, '.env'));
  const appEnv = (process.env.APP_ENV || dotenv.APP_ENV || 'development').toLowerCase().trim();
  if (['production', 'prod', 'staging', 'stage'].includes(appEnv)) {
    throw new Error(`SAFETY BLOCK: Refusing Playwright E2E run under APP_ENV='${appEnv}'.`);
  }

  if (await isPortListening(8000, '127.0.0.1')) {
    throw new Error(
      'SAFETY BLOCK: Port 8000 is already bound externally. Stop the non-test backend server before running Playwright so E2E never mutates portfolio_dev.'
    );
  }

  const pgHost = process.env.POSTGRES_HOST || dotenv.POSTGRES_HOST || '127.0.0.1';
  const pgPort = process.env.POSTGRES_PORT || dotenv.POSTGRES_PORT || '5432';
  const pgUser = process.env.POSTGRES_USER || dotenv.POSTGRES_USER || 'postgres';
  const pgPass = process.env.POSTGRES_PASSWORD ?? dotenv.POSTGRES_PASSWORD ?? '';

  if (!['127.0.0.1', 'localhost', '::1', 'postgres', 'db'].includes(pgHost.toLowerCase())) {
    throw new Error(`SAFETY BLOCK: Refusing Playwright E2E isolated DB on remote host '${pgHost}'.`);
  }

  const auth = pgPass ? `${pgUser}:${pgPass}@` : `${pgUser}@`;
  const e2eDbUrl = `postgresql+psycopg2://${auth}${pgHost}:${pgPort}/${E2E_DB_NAME}`;
  const pyBin = resolveVenvPython();

  const sharedEnv: NodeJS.ProcessEnv = {
    ...process.env,
    PYTHONPATH: APP_ROOT,
    APP_ENV: 'development',
    POSTGRES_HOST: pgHost,
    POSTGRES_PORT: pgPort,
    POSTGRES_USER: pgUser,
    POSTGRES_PASSWORD: pgPass,
    POSTGRES_DB: E2E_DB_NAME,
    DATABASE_URL: e2eDbUrl,
  };

  // Provision fresh disposable E2E database, run Alembic + reference seed
  execFileSync(
    pyBin,
    [
      '-c',
      [
        'import psycopg2, os',
        'from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT',
        'conn = psycopg2.connect(dbname="postgres", user=os.environ["POSTGRES_USER"], password=os.environ.get("POSTGRES_PASSWORD",""), host=os.environ["POSTGRES_HOST"], port=os.environ["POSTGRES_PORT"])',
        'conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)',
        'cur = conn.cursor()',
        `cur.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid();", ("${E2E_DB_NAME}",))`,
        `cur.execute('DROP DATABASE IF EXISTS "${E2E_DB_NAME}";')`,
        `cur.execute('CREATE DATABASE "${E2E_DB_NAME}";')`,
        'cur.close(); conn.close()',
      ].join('\n'),
    ],
    { cwd: APP_ROOT, env: sharedEnv, stdio: 'pipe' }
  );

  execFileSync(pyBin, ['-m', 'alembic', 'upgrade', 'head'], {
    cwd: APP_ROOT,
    env: sharedEnv,
    stdio: 'pipe',
  });

  execFileSync(
    pyBin,
    [
      '-c',
      [
        'from database.seed_reference_data import seed_development_user',
        'from backend.database.session import SessionLocal',
        'from backend.models import RiskQuestion, Security',
        'from backend.seed.seed_questionnaire import seed_risk_questions',
        'from backend.market_data.regime import seed_macro_and_news_data',
        'from backend.market_data.exchange_universe_sync import sync_full_exchange_universe, ensure_bse_exchange_and_listings',
        'from backend.seed.seed_market_universe import seed_market_universe',
        'db = SessionLocal()',
        'try:',
        '    if db.query(RiskQuestion).count() == 0: seed_risk_questions(db)',
        '    seed_development_user(db)',
        '    seed_macro_and_news_data(db)',
        '    if db.query(Security).count() < 2000:',
        '        try: sync_full_exchange_universe(db, populate_benchmark_prices=True)',
        '        except Exception: seed_market_universe(db); ensure_bse_exchange_and_listings(db)',
        'finally: db.close()',
      ].join('\n'),
    ],
    { cwd: APP_ROOT, env: sharedEnv, stdio: 'pipe' }
  );

  const logFd = fs.openSync(LOG_FILE, 'w');
  const child = spawn(
    pyBin,
    ['-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', '8000'],
    {
      cwd: APP_ROOT,
      env: sharedEnv,
      detached: true,
      stdio: ['ignore', logFd, logFd],
    }
  );
  child.unref();
  fs.closeSync(logFd);

  if (child.pid) {
    fs.writeFileSync(PID_FILE, String(child.pid), 'utf-8');
  }

  await waitForHealth('http://127.0.0.1:8000/api/health');
}
