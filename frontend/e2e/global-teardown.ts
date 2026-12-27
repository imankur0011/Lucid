/**
 * Playwright global teardown hook that stops the isolated E2E backend process.
 * Terminates connections and drops the disposable 'portfolio_e2e_isolated' database best-effort.
 */
import { execFileSync } from 'child_process';
import fs from 'fs';
import os from 'os';
import path from 'path';

const APP_ROOT = path.resolve(__dirname, '..', '..');
const E2E_DB_NAME = 'portfolio_e2e_isolated';
const PID_FILE = path.join(os.tmpdir(), 'lucid_e2e_uvicorn.pid');

/** Parses key-value pairs from a local .env file while skipping blank lines and comments. */
function readDotenv(dotenvPath: string): Record<string, string> {
  const out: Record<string, string> = {};
  if (!fs.existsSync(dotenvPath)) return out;
  for (const raw of fs.readFileSync(dotenvPath, 'utf-8').split(/\r?\n/)) {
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

/** Resolves the project virtual environment Python binary path across POSIX and Windows platforms. */
function resolveVenvPython(): string {
  const posixPy = path.join(APP_ROOT, '.venv', 'bin', 'python');
  if (fs.existsSync(posixPy)) return posixPy;
  const winPy = path.join(APP_ROOT, '.venv', 'Scripts', 'python.exe');
  if (fs.existsSync(winPy)) return winPy;
  return 'python3';
}

/** Stops the spawned E2E Uvicorn server and drops the disposable 'portfolio_e2e_isolated' database. */
export default async function globalTeardown(): Promise<void> {
  if (process.env.PLAYWRIGHT_USE_EXTERNAL_E2E_BACKEND === '1') {
    return;
  }

  if (fs.existsSync(PID_FILE)) {
    const rawPid = fs.readFileSync(PID_FILE, 'utf-8').trim();
    const pid = Number(rawPid);
    if (Number.isInteger(pid) && pid > 0) {
      try {
        process.kill(pid, 'SIGTERM');
      } catch {
        // Ignore if already stopped
      }
      await new Promise((r) => setTimeout(r, 800));
    }
    fs.unlinkSync(PID_FILE);
  }

  const dotenv = readDotenv(path.join(APP_ROOT, '.env'));
  const pgHost = process.env.POSTGRES_HOST || dotenv.POSTGRES_HOST || '127.0.0.1';
  const pgPort = process.env.POSTGRES_PORT || dotenv.POSTGRES_PORT || '5432';
  const pgUser = process.env.POSTGRES_USER || dotenv.POSTGRES_USER || 'postgres';
  const pgPass = process.env.POSTGRES_PASSWORD ?? dotenv.POSTGRES_PASSWORD ?? '';
  const pyBin = resolveVenvPython();

  try {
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
          'cur.close(); conn.close()',
        ].join('\n'),
      ],
      {
        cwd: APP_ROOT,
        env: {
          ...process.env,
          POSTGRES_HOST: pgHost,
          POSTGRES_PORT: pgPort,
          POSTGRES_USER: pgUser,
          POSTGRES_PASSWORD: pgPass,
        },
        stdio: 'pipe',
      }
    );
  } catch {
    // Best-effort cleanup
  }
}
