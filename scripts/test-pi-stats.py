#!/usr/bin/env python3
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMMAND = ROOT / "dot_local/bin/executable_pi-stats"
NOW = int(datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc).timestamp() * 1000)
HOUR = 3_600_000
DAY = 86_400_000


def iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def assistant(entry_id: str, ms: int, *, provider: str, model: str, usage: dict,
              api: str = "openai-completions", stop: str = "stop",
              error: str | None = None, duration: int | None = 1200) -> dict:
    message = {
        "role": "assistant",
        "content": [{"type": "text", "text": "ok"}],
        "api": api,
        "provider": provider,
        "model": model,
        "usage": usage,
        "stopReason": stop,
        "timestamp": ms,
    }
    if error is not None:
        message["errorMessage"] = error
    if duration is not None:
        message["durationMs"] = duration
    return {"type": "message", "id": entry_id, "parentId": "p", "timestamp": iso(ms), "message": message}


def session_header(cwd: str, ms: int = NOW) -> dict:
    return {"type": "session", "version": 3, "id": "session", "timestamp": iso(ms), "cwd": cwd}


def write_lines(path: Path, entries: list[dict], *, newline: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(entry) + "\n" for entry in entries)
    if not newline and text:
        text = text[:-1]
    with path.open("a", encoding="utf-8") as handle:
        handle.write(text)


def write_pricing(agent_dir: Path) -> None:
    agent_dir.mkdir(parents=True, exist_ok=True)
    (agent_dir / "models.json").write_text(json.dumps({
        "providers": {
            "priced": {
                "baseUrl": "https://api.example.test/v1",
                "api": "openai-completions",
                "models": [
                    {"id": "model-priced", "cost": {"input": 2, "output": 4, "cacheRead": 0.5, "cacheWrite": 1}},
                    {"id": "model-free", "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}},
                    {"id": "model-tier", "cost": {
                        "input": 1, "output": 2, "cacheRead": 0, "cacheWrite": 0,
                        "tiers": [{"inputTokensAbove": 1000, "input": 10, "output": 20}],
                    }},
                ],
            },
        },
    }), encoding="utf-8")
    (agent_dir / "models-store.json").write_text(json.dumps({
        "providers": {
            "catalog": {
                "models": [
                    {"id": "model-catalog", "cost": {"input": 3, "output": 6, "cacheRead": 0, "cacheWrite": 0}},
                ],
            },
        },
    }), encoding="utf-8")


class PiStatsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.sessions = self.base / "sessions"
        self.sessions.mkdir()
        self.agent_dir = self.base / "agent"
        write_pricing(self.agent_dir)
        self.db = self.base / "stats.db"

    def run_cli(self, *args: str, env: dict | None = None) -> subprocess.CompletedProcess[str]:
        command = [str(COMMAND), *args, "--db", str(self.db),
                   "--sessions-root", str(self.sessions), "--agent-dir", str(self.agent_dir)]
        return subprocess.run(command, capture_output=True, text=True,
                              env={**os.environ, **(env or {})})

    def rows(self) -> list[sqlite3.Row]:
        connection = sqlite3.connect(self.db)
        connection.row_factory = sqlite3.Row
        try:
            return connection.execute("SELECT * FROM messages ORDER BY entry_id").fetchall()
        finally:
            connection.close()

    def test_parses_costs_local_models_unpriced_and_nested_folders(self) -> None:
        session_a = self.sessions / "--Users-athal-code-work--" / "2026-12-31T10-00-00Z_a.jsonl"
        session_b = self.sessions / "--Users-athal-code-.worktrees-app-nested-folder--" / "2026-12-31T11-00-00Z_b.jsonl"
        write_lines(session_a, [
            session_header("/Users/athal/code/work", NOW - HOUR),
            {"type": "model_change", "id": "mc", "parentId": None, "timestamp": iso(NOW - HOUR),
             "provider": "priced", "modelId": "model-priced"},
            {"type": "message", "id": "u1", "parentId": "mc", "timestamp": iso(NOW - HOUR),
             "message": {"role": "user", "content": [{"type": "text", "text": "hi"}], "timestamp": NOW - HOUR}},
            assistant("e-recorded", NOW - HOUR, provider="priced", model="model-priced", usage={
                "input": 10, "output": 20, "cacheRead": 30, "cacheWrite": 40, "totalTokens": 100,
                "cost": {"input": 0.1, "output": 0.2, "cacheRead": 0.05, "cacheWrite": 0.01,
                         "total": 0.36, "totalFromProvider": True},
            }),
            assistant("e-missing", NOW - HOUR + 1000, provider="priced", model="model-priced", usage={
                "input": 1_000_000, "output": 500_000, "cacheRead": 200_000, "cacheWrite": 100_000,
                "totalTokens": 1_800_000,
            }),
            assistant("e-tier", NOW - HOUR + 2000, provider="priced", model="model-tier", usage={
                "input": 2000, "output": 1000, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 3000,
            }),
            assistant("e-local", NOW - HOUR + 3000, provider="llama.cpp", model="local-model", usage={
                "input": 500, "output": 100, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 600,
                "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "total": 0,
                         "totalFromProvider": False},
            }),
            assistant("e-unsupported-local", NOW - HOUR + 3500, provider="local-llama", model="Qwen", usage={
                "input": 500, "output": 100, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 600,
                "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "total": 0},
            }),
        ])
        write_lines(session_b, [
            session_header("/Users/athal/code/.worktrees/app/nested folder", NOW - HOUR),
            assistant("e-unknown", NOW - HOUR, provider="acme", model="mystery", usage={
                "input": 100, "output": 20, "cacheRead": 5, "cacheWrite": 0, "totalTokens": 125,
            }),
            assistant("e-unknown-zero", NOW - HOUR + 10, provider="acme", model="mystery", usage={
                "input": 100, "output": 20, "cacheRead": 5, "cacheWrite": 0, "totalTokens": 125,
                "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "total": 0},
            }),
            assistant("e-free", NOW - HOUR + 20, provider="priced", model="model-free", usage={
                "input": 100, "output": 20, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 120,
                "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "total": 0},
            }),
            assistant("e-catalog", NOW - HOUR + 30, provider="catalog", model="model-catalog", usage={
                "input": 1_000_000, "output": 0, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 1_000_000,
            }),
            assistant("e-provider-total-only", NOW - HOUR + 40, provider="priced", model="model-priced", usage={
                "input": 1_000_000, "output": 500_000, "cacheRead": 200_000, "cacheWrite": 100_000,
                "totalTokens": 1_800_000,
                "cost": {"total": 0.25},
            }, stop="error", error="upstream failed"),
        ])

        result = self.run_cli("sync")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Synced 10 new entries", result.stdout)

        rows = {row["entry_id"]: row for row in self.rows()}
        self.assertEqual(len(rows), 10)
        self.assertNotIn("u1", rows)

        recorded = rows["e-recorded"]
        self.assertEqual(recorded["folder"], "/Users/athal/code/work")
        self.assertEqual(recorded["model"], "model-priced")
        self.assertEqual(recorded["provider"], "priced")
        self.assertEqual(recorded["api"], "openai-completions")
        self.assertEqual(recorded["timestamp"], NOW - HOUR)
        self.assertEqual(recorded["duration"], 1200)
        self.assertIsNone(recorded["ttft"])
        self.assertAlmostEqual(recorded["cost_total"], 0.36)
        self.assertEqual(recorded["cost_unpriced"], 0)

        missing = rows["e-missing"]
        self.assertAlmostEqual(missing["cost_input"], 2.0)
        self.assertAlmostEqual(missing["cost_output"], 2.0)
        self.assertAlmostEqual(missing["cost_cache_read"], 0.1)
        self.assertAlmostEqual(missing["cost_cache_write"], 0.1)
        self.assertAlmostEqual(missing["cost_total"], 4.2)
        self.assertEqual(missing["cost_unpriced"], 0)

        tier = rows["e-tier"]
        self.assertAlmostEqual(tier["cost_total"], 0.04)
        self.assertEqual(tier["cost_unpriced"], 0)

        self.assertEqual(rows["e-local"]["cost_unpriced"], 0)
        self.assertEqual(rows["e-local"]["cost_total"], 0)
        self.assertEqual(rows["e-unsupported-local"]["cost_unpriced"], 0)
        self.assertEqual(rows["e-unknown"]["cost_unpriced"], 1)
        self.assertEqual(rows["e-unknown"]["cost_total"], 0)
        self.assertEqual(rows["e-unknown-zero"]["cost_unpriced"], 1)
        self.assertEqual(rows["e-free"]["cost_unpriced"], 0)
        self.assertEqual(rows["e-free"]["cost_total"], 0)
        self.assertAlmostEqual(rows["e-catalog"]["cost_total"], 3.0)
        self.assertEqual(rows["e-catalog"]["cost_unpriced"], 0)

        total_only = rows["e-provider-total-only"]
        self.assertEqual(total_only["folder"], "/Users/athal/code/.worktrees/app/nested folder")
        self.assertAlmostEqual(total_only["cost_total"], 0.25)
        self.assertAlmostEqual(total_only["cost_input"], 2.0)
        self.assertEqual(total_only["cost_unpriced"], 0)
        self.assertEqual(total_only["stop_reason"], "error")
        self.assertEqual(total_only["error_message"], "upstream failed")

    def test_incremental_sync_partial_lines_append_and_rewrite(self) -> None:
        path = self.sessions / "--Users-athal-code-proj--" / "session.jsonl"
        write_lines(path, [
            session_header("/Users/athal/code/proj", NOW - HOUR),
            assistant("e1", NOW - HOUR, provider="priced", model="model-priced", usage={
                "input": 1000, "output": 100, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 1100,
            }),
        ])
        result = self.run_cli("sync")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Synced 1 new entries", result.stdout)
        self.assertEqual(len(self.rows()), 1)

        # Unchanged resync is a no-op.
        result = self.run_cli("sync")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Synced 0 new entries from 0 files", result.stdout)

        # A line without its trailing newline is not consumed yet.
        second = assistant("e2", NOW - HOUR + 1000, provider="priced", model="model-priced", usage={
            "input": 2000, "output": 200, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 2200,
        })
        write_lines(path, [second], newline=False)
        result = self.run_cli("sync")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.rows()), 1)

        with path.open("a", encoding="utf-8") as handle:
            handle.write("\n")
        result = self.run_cli("sync")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Synced 1 new entries", result.stdout)
        rows = {row["entry_id"]: row for row in self.rows()}
        self.assertEqual(set(rows), {"e1", "e2"})
        # Headerless incremental chunk keeps the cwd from parser_state.
        self.assertEqual(rows["e2"]["folder"], "/Users/athal/code/proj")

        # Rewriting the file smaller resets its rows and re-ingests the new content.
        replacement = [
            session_header("/Users/athal/code/other", NOW - HOUR),
            assistant("e3", NOW - HOUR + 2000, provider="priced", model="model-priced", usage={
                "input": 3000, "output": 300, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 3300,
            }),
        ]
        path.write_text("".join(json.dumps(entry) + "\n" for entry in replacement), encoding="utf-8")
        result = self.run_cli("sync")
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = self.rows()
        self.assertEqual([row["entry_id"] for row in rows], ["e3"])
        self.assertEqual(rows[0]["folder"], "/Users/athal/code/other")

    def test_summary_windows_breakdowns_and_json(self) -> None:
        path = self.sessions / "--Users-athal-code-a--" / "session.jsonl"
        write_lines(path, [
            session_header("/Users/athal/code/a", NOW - 2 * HOUR),
            assistant("m1", NOW - HOUR, provider="priced", model="model-a", usage={
                "input": 1_000_000, "output": 0, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 1_000_000,
                "cost": {"input": 1.0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "total": 1.0},
            }),
            assistant("m2", NOW - 2 * HOUR, provider="priced", model="model-a", usage={
                "input": 0, "output": 1_000_000, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 1_000_000,
                "cost": {"input": 0, "output": 2.0, "cacheRead": 0, "cacheWrite": 0, "total": 2.0},
            }, stop="error", error="boom"),
            assistant("m3", NOW - 5 * DAY, provider="priced", model="model-b", usage={
                "input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 500_000,
                "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "total": 5.0},
            }),
            assistant("m4", NOW - 40 * DAY, provider="priced", model="model-c", usage={
                "input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 100,
                "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "total": 50.0},
            }),
            assistant("m5", NOW + DAY, provider="priced", model="model-future", usage={
                "input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 100,
                "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "total": 50.0},
            }),
        ])
        other = self.sessions / "--Users-athal-code-b--" / "session.jsonl"
        write_lines(other, [
            session_header("/Users/athal/code/b", NOW - 2 * HOUR),
            assistant("m6", NOW - 30 * DAY + 1000, provider="acme", model="unpriced", usage={
                "input": 100, "output": 10, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 110,
            }),
        ])

        result = self.run_cli("--now", str(NOW), "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["generatedAt"], NOW)
        day = payload["day"]
        month = payload["month"]
        self.assertAlmostEqual(day["cost"], 3.0)
        self.assertEqual(day["requests"], 2)
        self.assertEqual(day["errors"], 1)
        self.assertEqual(day["tokens"], 2_000_000)
        self.assertEqual(day["inputTokens"], 1_000_000)
        self.assertEqual(day["outputTokens"], 1_000_000)
        self.assertEqual(day["cacheReadTokens"], 0)
        self.assertEqual(day["models"][0]["name"], "model-a")
        self.assertEqual(day["folders"][0]["name"], "/Users/athal/code/a")

        self.assertAlmostEqual(month["cost"], 8.0)
        self.assertEqual(month["requests"], 4)
        self.assertEqual(month["unpriced"], 1)
        self.assertEqual([row["name"] for row in month["models"]], ["model-b", "model-a", "unpriced"])
        self.assertEqual([row["name"] for row in month["folders"]],
                         ["/Users/athal/code/a", "/Users/athal/code/b"])

        text = self.run_cli("--now", str(NOW))
        self.assertEqual(text.returncode, 0, text.stderr)
        self.assertIn("Pi Stats", text.stdout)
        self.assertIn("title: $3.00", text.stdout)
        self.assertIn("24h: $3.00, 2M tokens", text.stdout)
        self.assertIn("30d: $8.00, 3M tokens", text.stdout)
        self.assertIn("1 unpriced request (cost is a lower bound)", text.stdout)
        self.assertIn("model-a: $3.00", text.stdout)

    def test_env_paths_and_omp_reader_compatibility(self) -> None:
        path = self.sessions / "--Users-athal-code-a--" / "session.jsonl"
        write_lines(path, [
            session_header("/Users/athal/code/a", NOW - HOUR),
            assistant("e1", NOW - HOUR, provider="priced", model="model-priced", usage={
                "input": 1000, "output": 500, "cacheRead": 200, "cacheWrite": 0, "totalTokens": 1700,
                "cost": {"input": 0.002, "output": 0.002, "cacheRead": 0.001, "cacheWrite": 0,
                         "total": 0.005},
            }),
        ])
        xdg = self.base / "xdg"
        env = {"XDG_DATA_HOME": str(xdg), "PI_STATS_DB": ""}
        result = subprocess.run(
            [str(COMMAND), "sync", "--sessions-root", str(self.sessions),
             "--agent-dir", str(self.agent_dir)],
            capture_output=True, text=True, env={**os.environ, **env},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        xdg_db = xdg / "pi/stats.db"
        self.assertTrue(xdg_db.exists())

        override = self.base / "override.db"
        env = {"XDG_DATA_HOME": str(xdg), "PI_STATS_DB": str(override)}
        result = subprocess.run(
            [str(COMMAND), "sync", "--sessions-root", str(self.sessions),
             "--agent-dir", str(self.agent_dir)],
            capture_output=True, text=True, env={**os.environ, **env},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(override.exists())

        # The omp-stats-menubar StatsReader queries with pinned index names.
        connection = sqlite3.connect(override)
        try:
            aggregate = connection.execute(
                "SELECT count(*), coalesce(sum(cost_total), 0), coalesce(sum(total_tokens), 0),"
                " coalesce(sum(input_tokens), 0), coalesce(sum(output_tokens), 0),"
                " coalesce(sum(cache_read_tokens), 0), coalesce(sum(cost_unpriced), 0),"
                " coalesce(sum(stop_reason = 'error'), 0), coalesce(max(timestamp), 0)"
                " FROM messages INDEXED BY idx_messages_timestamp_entry"
                " WHERE timestamp >= ? AND timestamp <= ?",
                (NOW - DAY, NOW),
            ).fetchone()
            self.assertEqual(aggregate[0], 1)
            self.assertAlmostEqual(aggregate[1], 0.005)
            self.assertEqual(aggregate[2], 1700)
            models = connection.execute(
                "SELECT model, sum(cost_total), sum(total_tokens), count(*)"
                " FROM messages INDEXED BY idx_messages_timestamp_model_provider"
                " WHERE timestamp >= ? AND timestamp <= ?"
                " GROUP BY model ORDER BY sum(cost_total) DESC, sum(total_tokens) DESC, model ASC"
                " LIMIT 5",
                (NOW - DAY, NOW),
            ).fetchall()
            self.assertEqual(models[0][0], "model-priced")
            folders = connection.execute(
                "SELECT folder, sum(cost_total), sum(total_tokens), count(*)"
                " FROM messages INDEXED BY idx_messages_timestamp_folder"
                " WHERE timestamp >= ? AND timestamp <= ?"
                " GROUP BY folder ORDER BY sum(cost_total) DESC, sum(total_tokens) DESC, folder ASC"
                " LIMIT 5",
                (NOW - DAY, NOW),
            ).fetchall()
            self.assertEqual(folders[0][0], "/Users/athal/code/a")
            offsets = connection.execute(
                "SELECT session_file, offset, last_modified, parser_state FROM file_offsets"
            ).fetchall()
            self.assertEqual(len(offsets), 1)
            self.assertEqual(json.loads(offsets[0][3])["cwd"], "/Users/athal/code/a")
        finally:
            connection.close()

    def test_watch_syncs_appended_session(self) -> None:
        path = self.sessions / "--Users-athal-code-watch--" / "session.jsonl"
        write_lines(path, [
            session_header("/Users/athal/code/watch", NOW - HOUR),
            assistant("e1", NOW - HOUR, provider="priced", model="model-priced", usage={
                "input": 100, "output": 10, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 110,
                "cost": {"input": 0.0001, "output": 0.0001, "cacheRead": 0, "cacheWrite": 0,
                         "total": 0.0002},
            }),
        ])
        process = subprocess.Popen(
            [str(COMMAND), "watch", "--interval", "0.1", "--db", str(self.db),
             "--sessions-root", str(self.sessions), "--agent-dir", str(self.agent_dir)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            deadline = time.time() + 5
            while time.time() < deadline and not self.db.exists():
                time.sleep(0.05)
            self.assertTrue(self.db.exists())
            write_lines(path, [assistant("e2", NOW - HOUR + 10, provider="priced",
                                         model="model-priced", usage={
                                             "input": 200, "output": 20, "cacheRead": 0,
                                             "cacheWrite": 0, "totalTokens": 220,
                                             "cost": {"input": 0.0002, "output": 0.0002,
                                                      "cacheRead": 0, "cacheWrite": 0,
                                                      "total": 0.0004},
                                         })])
            deadline = time.time() + 5
            count = 0
            while time.time() < deadline:
                try:
                    count = len(self.rows())
                except sqlite3.Error:
                    count = 0
                if count == 2:
                    break
                time.sleep(0.05)
            self.assertEqual(count, 2)
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
            process.stdout.close()
            process.stderr.close()


if __name__ == "__main__":
    unittest.main()
