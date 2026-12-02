#!/usr/bin/env python3
"""PLAN-064 B-A07: Permanent ACE acceptance suite for 038-minesweeper.

Covers AC-A07 (fixed deterministic board reveal/flag/unflag/loss/reset,
bad actions preserve board, difficulty switching 9x9/16x16/30x16, dual-instance
isolation, close/late/reopen lifecycle, and negative no-fallback control)
through the prepared ACE candidate tool (`AUTO_UI_TOOL_BIN`, `AUTO_UI_ENGINE=ace`).
Never compiles prerequisites.

Usage:
    AUTO_UI_TOOL_BIN=<path/to/auto-ui-tool.exe> python -m unittest tests/ace_acceptance.py -v
"""

import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
APP_ENTRY = APP_ROOT / "src" / "front" / "app.at"

# Fixed top-bar action target indices (verified against ace_node_desktop package frame).
ACT_RESET = 0
ACT_BEGINNER = 1
ACT_INTERMEDIATE = 2
ACT_EXPERT = 3


def reveal_target(cell_idx: int) -> int:
    return 4 + 2 * cell_idx


def flag_target(cell_idx: int) -> int:
    return 5 + 2 * cell_idx


def deterministic_mines(rows: int, cols: int, mine_count: int, first_x: int, first_y: int):
    """Independent oracle mirroring minesweeper_store.at LCG placement (in placement order)."""
    mines = []
    seen = set()
    attempts = 0
    max_attempts = mine_count * 50 + 100
    while len(mines) < mine_count and attempts < max_attempts:
        attempts += 1
        seed = (attempts * 31 + 17) % 997
        rr = seed % (rows * cols)
        rx, ry = rr // cols, rr % cols
        if abs(rx - first_x) > 1 or abs(ry - first_y) > 1:
            idx = rx * cols + ry
            if idx not in seen:
                seen.add(idx)
                mines.append(idx)
    return mines


def minimal_win_clicks(rows: int, cols: int, mine_count: int, first_x: int, first_y: int):
    """Independent oracle computing minimal reveal sequence to clear all non-mine cells."""
    mines = set(deterministic_mines(rows, cols, mine_count, first_x, first_y))
    adj = {}
    for idx in range(rows * cols):
        r, c = divmod(idx, cols)
        adj[idx] = sum(
            1
            for dr in (-1, 0, 1)
            for dc in (-1, 0, 1)
            if (dr or dc)
            and 0 <= r + dr < rows
            and 0 <= c + dc < cols
            and (r + dr) * cols + (c + dc) in mines
        )
    revealed = set()

    def reveal_sim(start_idx: int):
        stack = [start_idx]
        while stack:
            u = stack.pop()
            if u in revealed or u in mines:
                continue
            revealed.add(u)
            if adj[u] == 0:
                r, c = divmod(u, cols)
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        if (dr or dc) and 0 <= r + dr < rows and 0 <= c + dc < cols:
                            stack.append((r + dr) * cols + (c + dc))

    first_idx = first_x * cols + first_y
    clicks = [first_idx]
    reveal_sim(first_idx)
    for idx in range(rows * cols):
        if idx not in mines and idx not in revealed and adj[idx] == 0:
            clicks.append(idx)
            reveal_sim(idx)
    for idx in range(rows * cols):
        if idx not in mines and idx not in revealed:
            clicks.append(idx)
            reveal_sim(idx)
    assert len(revealed) == rows * cols - mine_count
    return clicks


# First click at (0, 0) -> cell 0; first deterministic mine on 9x9/10 is cell 48 (5, 3).
FIRST_CLICK_CELL = 0
FIRST_MINE_CELL = deterministic_mines(9, 9, 10, 0, 0)[0]
assert FIRST_MINE_CELL == 48, f"unexpected deterministic mine index: {FIRST_MINE_CELL}"
WIN_CLICKS = minimal_win_clicks(9, 9, 10, 0, 0)


def require_tool() -> Path:
    raw = os.environ.get("AUTO_UI_TOOL_BIN", "").strip()
    if not raw:
        raise RuntimeError(
            "ace_acceptance: AUTO_UI_TOOL_BIN is not set (prepared ACE candidate tool required; tests never build)"
        )
    tool = Path(raw)
    if not tool.is_file():
        raise RuntimeError(f"ace_acceptance: prepared AUTO_UI_TOOL_BIN missing: {tool}")
    return tool


def script_clicks(targets, start_tick=1, instance=0):
    return [f"{start_tick + i}:click:{instance}:{t}" for i, t in enumerate(targets)]


def run_ace_window(script_parts, instances=1, hold_ms=9000, min_frames=1):
    tool = require_tool()
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="p064-a07-mine-") as tmp:
        ev_path = Path(tmp) / "evidence.json"
        env = os.environ.copy()
        env["AUTO_UI_ENGINE"] = "ace"
        env["AUTO_UI_INSTANCES"] = str(instances)
        env["AUTO_UI_HOLD_MS"] = str(hold_ms)
        env["AUTO_UI_MIN_FRAMES"] = str(min_frames)
        env["AUTO_UI_TICK_INTERVAL_MS"] = "5"
        env["AUTO_UI_EVIDENCE_PATH"] = str(ev_path)
        if script_parts:
            env["AUTO_UI_SCRIPT"] = ",".join(script_parts)
        else:
            env.pop("AUTO_UI_SCRIPT", None)
        proc = subprocess.run(
            [str(tool), "--internal-vm-exec-ace", str(APP_ENTRY)],
            cwd=str(APP_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        elapsed = time.perf_counter() - started
        if proc.returncode != 0:
            raise AssertionError(
                f"ACE window failed (exit {proc.returncode}, {elapsed:.3f}s)\n"
                f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
            )
        if not ev_path.is_file():
            raise AssertionError(f"evidence file missing after exit 0: {ev_path}")
        data = json.loads(ev_path.read_text(encoding="utf-8"))
        if data.get("engine") != "package":
            raise AssertionError(
                f"expected ACE package engine, got {data.get('engine')!r}"
            )
        return data, elapsed


def state_of(evidence, instance=0):
    return dict(evidence["frames"][instance]["states"])


def covered_count(evidence, instance=0):
    return evidence["frames"][instance]["labels"].count("\u3000")


def non_tick_log(evidence):
    return [entry for entry in evidence.get("dispatch_log", []) if entry.get("msg") != "Tick"]


class TestMinesweeperAceAcceptance(unittest.TestCase):
    def test_t1_structure_and_initial_state(self):
        ev, elapsed = run_ace_window([])
        self.assertEqual(ev["node"], "App")
        self.assertEqual(ev["errors"], [])
        self.assertGreaterEqual(ev["frames_rendered"], 1)
        st = state_of(ev)
        self.assertEqual(st["st_rows"], "9")
        self.assertEqual(st["st_cols"], "9")
        self.assertEqual(st["st_mine_count"], "10")
        self.assertEqual(st["st_difficulty"], "beginner")
        self.assertEqual(st["st_game_state"], "ready")
        self.assertEqual(st["st_flags_placed"], "0")
        self.assertEqual(st["st_face_icon"], "\U0001f642")
        self.assertEqual(st["st_mines_label"], "\U0001f4a3 10")
        self.assertEqual(covered_count(ev), 81)
        print(f"  [t1_init] {elapsed:.3f}s")

    def test_t2_reveal_safe_first_click_and_flood_fill(self):
        ev, elapsed = run_ace_window(script_clicks([reveal_target(FIRST_CLICK_CELL)]))
        self.assertEqual(ev["errors"], [])
        st = state_of(ev)
        self.assertEqual(st["st_game_state"], "playing")
        self.assertEqual(st["st_face_icon"], "\U0001f642")
        self.assertEqual(st["st_flags_placed"], "0")
        self.assertLess(covered_count(ev), 81, "revealing (0,0) must uncover at least one cell")
        print(f"  [t2_reveal] {elapsed:.3f}s")

    def test_t3_flag_unflag_and_bad_actions_preserve_board(self):
        # 1. Reveal safe (0,0) -> playing
        # 2. Flag deterministic mine cell 48 -> flags=1
        # 3. Bad action A: Reveal flagged mine cell 48 -> MUST be ignored (still playing, flags=1)
        # 4. Bad action B: Flag already-revealed cell 0 -> MUST be ignored (flags still 1)
        # 5. Unflag cell 48 -> flags=0
        ev, elapsed = run_ace_window(
            script_clicks([
                reveal_target(FIRST_CLICK_CELL),
                flag_target(FIRST_MINE_CELL),
                reveal_target(FIRST_MINE_CELL),
                flag_target(FIRST_CLICK_CELL),
                flag_target(FIRST_MINE_CELL),
            ])
        )
        self.assertEqual(ev["errors"], [])
        log = non_tick_log(ev)
        self.assertEqual(len(log), 5, f"expected 5 non-tick actions: {[e['msg'] for e in log]}")
        s1 = dict(log[1]["states"])
        s2 = dict(log[2]["states"])
        s3 = dict(log[3]["states"])
        s4 = dict(log[4]["states"])
        self.assertEqual(s1["st_game_state"], "playing")
        self.assertEqual(s1["st_flags_placed"], "1")
        self.assertEqual(s1["st_mines_label"], "\U0001f4a3 9")
        # Bad action A (reveal flagged mine) leaves full game state unchanged.
        self.assertEqual(s2, s1)
        # Bad action B (flag already-revealed cell) leaves full game state unchanged.
        self.assertEqual(s3, s1)
        # Unflag restores 0 flags and 10 remaining mines.
        self.assertEqual(s4["st_game_state"], "playing")
        self.assertEqual(s4["st_flags_placed"], "0")
        self.assertEqual(s4["st_mines_label"], "\U0001f4a3 10")
        print(f"  [t3_flag_bad] {elapsed:.3f}s")

    def test_t4a_mine_hit_loss_bad_post_loss_click_and_reset(self):
        # 1. Reveal safe (0,0) -> playing
        # 2. Reveal deterministic mine cell 48 -> lost (😵)
        # 3. Bad action C: Flag cell 80 after loss -> full state unchanged (still lost, flags=0)
        # 4. Reset -> ready (🙂, 81 covered cells, 💣 10)
        ev, elapsed = run_ace_window(
            script_clicks([
                reveal_target(FIRST_CLICK_CELL),
                reveal_target(FIRST_MINE_CELL),
                flag_target(80),
                ACT_RESET,
            ])
        )
        self.assertEqual(ev["errors"], [])
        log = non_tick_log(ev)
        self.assertEqual(len(log), 4, f"expected 4 non-tick actions: {[e['msg'] for e in log]}")
        after_mine = dict(log[1]["states"])
        after_bad_flag = dict(log[2]["states"])
        after_reset = state_of(ev)
        self.assertEqual(after_mine["st_game_state"], "lost")
        self.assertEqual(after_mine["st_face_icon"], "\U0001f635")
        self.assertEqual(after_bad_flag, after_mine)
        self.assertEqual(after_reset["st_game_state"], "ready")
        self.assertEqual(after_reset["st_face_icon"], "\U0001f642")
        self.assertEqual(after_reset["st_flags_placed"], "0")
        self.assertEqual(after_reset["st_mines_label"], "\U0001f4a3 10")
        self.assertEqual(covered_count(ev), 81)
        print(f"  [t4a_loss_reset] {elapsed:.3f}s")

    def test_t4b_deterministic_win_all_safe_cells(self):
        # Reveal every safe cell on the deterministic 9x9/10 board -> won (😎).
        ev, elapsed = run_ace_window(
            script_clicks([reveal_target(idx) for idx in WIN_CLICKS])
        )
        self.assertEqual(ev["errors"], [])
        st = state_of(ev)
        self.assertEqual(st["st_game_state"], "won")
        self.assertEqual(st["st_face_icon"], "\U0001f60e")
        print(f"  [t4b_win] {elapsed:.3f}s")

    def test_t5_difficulty_switching_dynamic_grid(self):
        # Beginner (9x9/10) -> Intermediate (16x16/40) -> Expert (16x30/99) -> Beginner (9x9/10).
        ev, elapsed = run_ace_window(
            script_clicks([ACT_INTERMEDIATE, ACT_EXPERT, ACT_BEGINNER])
        )
        self.assertEqual(ev["errors"], [])
        log = non_tick_log(ev)
        self.assertEqual(len(log), 3, f"expected 3 difficulty switches: {[e['msg'] for e in log]}")
        s_mid = dict(log[0]["states"])
        s_exp = dict(log[1]["states"])
        s_beg = state_of(ev)
        self.assertEqual((s_mid["st_difficulty"], s_mid["st_rows"], s_mid["st_cols"], s_mid["st_mine_count"]), ("intermediate", "16", "16", "40"))
        self.assertEqual((s_exp["st_difficulty"], s_exp["st_rows"], s_exp["st_cols"], s_exp["st_mine_count"]), ("expert", "16", "30", "99"))
        self.assertEqual((s_beg["st_difficulty"], s_beg["st_rows"], s_beg["st_cols"], s_beg["st_mine_count"]), ("beginner", "9", "9", "10"))
        self.assertEqual(covered_count(ev), 81)
        print(f"  [t5_difficulty] {elapsed:.3f}s")

    def test_t6_dual_instance_isolation(self):
        steps = [
            f"1:click:0:{reveal_target(FIRST_CLICK_CELL)}",
            f"2:click:0:{flag_target(FIRST_MINE_CELL)}",
        ]
        ev, elapsed = run_ace_window(steps, instances=2)
        self.assertEqual(ev["errors"], [])
        st0 = state_of(ev, 0)
        st1 = state_of(ev, 1)
        self.assertEqual(st0["st_game_state"], "playing")
        self.assertEqual(st0["st_flags_placed"], "1")
        self.assertIn("\U0001f6a9", ev["frames"][0]["labels"])
        self.assertEqual(st1["st_game_state"], "ready")
        self.assertEqual(st1["st_flags_placed"], "0")
        self.assertNotIn("\U0001f6a9", ev["frames"][1]["labels"])
        self.assertEqual(covered_count(ev, 1), 81)
        print(f"  [t6_dual_iso] {elapsed:.3f}s")

    def test_t7_close_late_click_and_reopen_lifecycle(self):
        ev, elapsed = run_ace_window(
            [f"1:click:0:{flag_target(FIRST_MINE_CELL)}", "2:close", "3:late", "4:reopen"]
        )
        self.assertEqual(ev["errors"], [])
        sessions = ev.get("sessions", [])
        self.assertGreaterEqual(len(sessions), 2, f"expected close+reopen sessions: {sessions}")
        first, second = sessions[0], sessions[1]
        self.assertTrue(first.get("closed"), f"session 0 must be closed: {first}")
        self.assertGreaterEqual(first.get("applies", 0), 1, f"pre-close click must apply: {first}")
        self.assertGreaterEqual(first.get("late_dropped", 0), 1, f"late click must be dropped: {first}")
        self.assertFalse(second.get("closed"), f"reopened session must stay open: {second}")
        self.assertGreater(second.get("generation", 0), first.get("generation", 0))
        st = state_of(ev)
        self.assertEqual(st["st_game_state"], "ready")
        self.assertEqual(st["st_flags_placed"], "0")
        print(f"  [t7_lifecycle] {elapsed:.3f}s")

    def test_t8_negative_legacy_engine_refused_without_fallback(self):
        tool = require_tool()
        started = time.perf_counter()
        env = os.environ.copy()
        env["AUTO_UI_ENGINE"] = "vm"
        proc = subprocess.run(
            [str(tool), "--internal-vm-exec-ace", str(APP_ENTRY)],
            cwd=str(APP_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        elapsed = time.perf_counter() - started
        self.assertNotEqual(proc.returncode, 0, "legacy engine name must be refused")
        combined = proc.stdout + proc.stderr
        self.assertIn("requires AUTO_UI_ENGINE=ace|a2r|ac", combined)
        print(f"  [t8_neg_legacy] {elapsed:.3f}s")


if __name__ == "__main__":
    unittest.main()
