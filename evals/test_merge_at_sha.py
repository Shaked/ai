import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/dispatcher-board/skills/dispatcher-board/scripts/merge-at-sha.sh"
SHA = "a" * 40
STUB = """#!/bin/bash
echo "$*" >> "$STUB_LOG"
case "$*" in
  *"-X PUT"*) echo '{"sha": "merged1"}' ;;
  *review_threads*) cat "$STUB_THREADS"; exit "${STUB_THREADS_RC:-0}" ;;
  */pulls/*) echo "{\\"head\\": {\\"sha\\": \\"$STUB_HEAD\\"}}" ;;
  *commits/merged1/check-runs*) if [ -n "${STUB_MAIN_RC:-}" ]; then exit "$STUB_MAIN_RC"; fi; if [ -n "${STUB_CHECKS:-}" ]; then echo "$STUB_CHECKS"; else echo '{"check_runs": []}'; fi ;;
  */check-runs*) if [ -n "${STUB_CHECKS:-}" ]; then echo "$STUB_CHECKS"; else echo '{"check_runs": []}'; fi; exit "${STUB_CHECKS_RC:-0}" ;;
  */workflows/*) echo "{\\"total_count\\": 1, \\"workflow_runs\\": [{\\"status\\": \\"${STUB_DEPLOY:-in_progress}\\", \\"conclusion\\": \\"success\\"}]}" ;;
  */actions/runs*) echo '{"total_count": 0}' ;;
esac
"""


class MergeAtShaTest(unittest.TestCase):
    def run_script(self, args, head=SHA, threads="[]", extra=None, threads_rc=0, env_extra=None, cfg_extra=None):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "bin").mkdir()
            gh = d / "bin/gh-stub"
            gh.write_text(STUB)
            gh.chmod(0o755)
            (d / "threads.json").write_text(threads)
            cfg = {"repo": "example/app", "deploy": {"workflowId": 123, **(extra or {})}, **(cfg_extra or {})}
            (d / "cfg.json").write_text(json.dumps(cfg))
            env = {**os.environ, "GH": str(gh), "DISPATCHER_CONFIG": str(d / "cfg.json"), **(env_extra or {}),
                   "STUB_LOG": str(d / "log"), "STUB_HEAD": head, "STUB_THREADS": str(d / "threads.json"),
                   "STUB_THREADS_RC": str(threads_rc)}
            result = subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, text=True, timeout=60)
            log = (d / "log").read_text() if (d / "log").exists() else ""
        return result, log

    def test_moved_head_stops_without_a_merge_call(self):
        result, log = self.run_script(["-", f"9:{SHA}"], head="b" * 40)
        self.assertEqual(result.returncode, 1)
        self.assertIn("STOP 9 head moved to " + "b" * 40, result.stdout)
        self.assertNotIn("-X PUT", log)

    def test_open_review_thread_stops_without_a_merge_call(self):
        result, log = self.run_script(["-", f"9:{SHA}"], threads='[{"resolved": false}, {"resolved": true}]')
        self.assertEqual(result.returncode, 1)
        self.assertIn("STOP 9 has 1 open threads", result.stdout)
        self.assertNotIn("-X PUT", log)

    def test_unreadable_review_threads_stop_without_a_merge_call(self):
        result, log = self.run_script(["-", f"9:{SHA}"], threads='{"message":"Not Found"}', threads_rc=1)
        self.assertEqual(result.returncode, 1)
        self.assertIn("STOP 9 cannot read review threads", result.stdout)
        self.assertNotIn("-X PUT", log)

    def test_threads_without_resolved_field_stop_without_a_merge_call(self):
        result, log = self.run_script(["-", f"9:{SHA}"], threads='[{"id": 1}]')
        self.assertIn("STOP 9 cannot read review threads", result.stdout)
        self.assertNotIn("-X PUT", log)

    def test_non_integer_wait_setting_stops_before_any_call(self):
        result, log = self.run_script(["-", f"9:{SHA}"], extra={"maxWaitSeconds": "1h"})
        self.assertEqual(result.returncode, 2)
        self.assertIn("STOP deploy.maxWaitSeconds must be a whole number", result.stdout)
        self.assertEqual(log, "")

    def test_stuck_previous_deploy_stops_at_the_wait_cap(self):
        result, log = self.run_script(["c" * 40, f"9:{SHA}"], extra={"maxWaitSeconds": 0})
        self.assertEqual(result.returncode, 1)
        self.assertIn("STOP prev deploy not success", result.stdout)
        self.assertNotIn("-X PUT", log)

    def test_paginated_and_unlisted_conclusions(self):
        lib = SCRIPT.read_text()
        py = lib.split("<<'PY'\n")[1].split("\nPY\n")[0]
        pages = ('{"check_runs": [{"name": "a", "status": "completed", "conclusion": "success"}]}\n'
                 '{"check_runs": [{"name": "b", "status": "queued", "conclusion": null},'
                 '{"name": "c", "status": "completed", "conclusion": "action_required"}]}')
        def run(mode):
            with tempfile.TemporaryDirectory() as d:
                cfg = Path(d) / "c.json"
                cfg.write_text(json.dumps({"acceptedRed": []}))
                return subprocess.run(["python3", "-c", py, mode], input=pages, text=True, capture_output=True,
                                      env={**os.environ, "DISPATCHER_CONFIG": str(cfg)}).stdout.strip()
        self.assertEqual(run("incomplete"), "1")
        self.assertEqual(run("bad"), "c")

    def test_happy_path_merges_at_the_sha(self):
        result, log = self.run_script(["-", f"9:{SHA}"], env_extra={"STUB_DEPLOY": "completed"})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("merged 9 as merged1", result.stdout)
        self.assertIn("deploy merged1: success", result.stdout)
        self.assertEqual(result.stdout.strip().splitlines()[-1], "ALL-DONE")
        put = [line for line in log.splitlines() if "-X PUT" in line]
        self.assertEqual(len(put), 1)
        self.assertIn(f"sha={SHA}", put[0])

    def test_zero_quiet_seconds_still_merges(self):
        result, log = self.run_script(["-", f"9:{SHA}"], extra={"quietSeconds": 0}, env_extra={"STUB_DEPLOY": "completed"})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip().splitlines()[-1], "ALL-DONE")

    def test_bad_pair_stops_before_any_call(self):
        for pair in ("9", "x:" + SHA, "9:abc", f"9:{SHA}; rm"):
            result, log = self.run_script(["-", pair])
            self.assertEqual(result.returncode, 2)
            self.assertIn("STOP bad pair", result.stdout)
            self.assertEqual(log, "")

    def test_red_checks_on_the_sha_stop_without_a_merge_call(self):
        checks = '{"check_runs": [{"name": "build", "status": "completed", "conclusion": "failure"}]}'
        result, log = self.run_script(["-", f"9:{SHA}"], env_extra={"STUB_CHECKS": checks})
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"STOP 9 checks not green on {SHA}", result.stdout)
        self.assertNotIn("-X PUT", log)

    def test_head_and_threads_are_read_after_the_quiet_wait(self):
        result, log = self.run_script(["-", f"9:{SHA}"], env_extra={"STUB_DEPLOY": "completed"})
        lines = log.splitlines()
        quiet = max(i for i, line in enumerate(lines) if "actions/runs?event=pull_request" in line)
        head = next(i for i, line in enumerate(lines) if line.endswith("/pulls/9"))
        threads = next(i for i, line in enumerate(lines) if "review_threads" in line)
        put = next(i for i, line in enumerate(lines) if "-X PUT" in line)
        self.assertLess(quiet, head)
        self.assertEqual((head + 1, threads + 1), (threads, put))
        self.assertIn("--paginate", lines[threads])

    def test_open_threads_on_a_later_page_stop(self):
        result, log = self.run_script(["-", f"9:{SHA}"], threads='[{"resolved": true}]\n[{"resolved": false}]')
        self.assertIn("STOP 9 has 1 open threads", result.stdout)
        self.assertNotIn("-X PUT", log)

    def test_notify_is_a_known_key_with_three_values(self):
        for value in ("label", "workflow", "none"):
            result, _ = self.run_script(["-", f"9:{SHA}"], extra={"quietSeconds": "x"}, cfg_extra={"notify": value})
            self.assertIn("STOP deploy.quietSeconds must be", result.stdout)
        result, _ = self.run_script(["-", f"9:{SHA}"], cfg_extra={"notify": "telegram"})
        self.assertIn("STOP config notify refused", result.stdout)

    def test_handover_tokens_is_a_known_key(self):
        # The first unknown key is the one reported, so a known key before an unknown one is passed over.
        result, log = self.run_script(["-", f"9:{SHA}"], cfg_extra={"handoverTokens": 400000, "surprise": 1})
        self.assertIn("STOP config surprise refused", result.stdout)
        self.assertEqual(log, "")

    def test_unknown_config_key_is_refused(self):
        for cfg, key in (({"surprise": 1}, "surprise"), ({"limits": {"allowForce": True}}, "allowForce")):
            result, log = self.run_script(["-", f"9:{SHA}"], cfg_extra=cfg)
            self.assertEqual(result.returncode, 2)
            self.assertIn(f"STOP config {key} refused", result.stdout)
            self.assertEqual(log, "")
        result, log = self.run_script(["-", f"9:{SHA}"], extra={"bogus": 1})
        self.assertIn("STOP config deploy.bogus refused", result.stdout)

    def test_only_the_newest_run_of_a_check_counts(self):
        def checks(*conclusions):
            runs = [{"id": i, "name": "gate", "status": "completed", "conclusion": c} for i, c in enumerate(conclusions, 1)]
            return json.dumps({"check_runs": runs})
        result, log = self.run_script(["-", f"9:{SHA}"], env_extra={"STUB_DEPLOY": "completed", "STUB_CHECKS": checks("cancelled", "success")})
        self.assertEqual(result.stdout.strip().splitlines()[-1], "ALL-DONE")
        result, log = self.run_script(["-", f"9:{SHA}"], env_extra={"STUB_CHECKS": checks("success", "failure")})
        self.assertIn(f"STOP 9 checks not green on {SHA}", result.stdout)
        self.assertNotIn("-X PUT", log)

    def test_same_check_name_from_two_apps_both_count(self):
        runs = [{"id": 1, "app": {"id": 10}, "name": "gate", "status": "completed", "conclusion": "failure"},
                {"id": 2, "app": {"id": 20}, "name": "gate", "status": "completed", "conclusion": "success"}]
        result, log = self.run_script(["-", f"9:{SHA}"], env_extra={"STUB_CHECKS": json.dumps({"check_runs": runs})})
        self.assertIn(f"STOP 9 checks not green on {SHA}", result.stdout)
        self.assertNotIn("-X PUT", log)

    def test_runs_without_ids_keep_the_last_one(self):
        runs = [{"name": "gate", "status": "completed", "conclusion": "failure"},
                {"name": "gate", "status": "completed", "conclusion": "success"}]
        result, log = self.run_script(["-", f"9:{SHA}"], env_extra={"STUB_DEPLOY": "completed", "STUB_CHECKS": json.dumps({"check_runs": runs})})
        self.assertEqual(result.stdout.strip().splitlines()[-1], "ALL-DONE")

    def test_unreadable_checks_of_the_previous_merge_say_unknown(self):
        result, log = self.run_script(["c" * 40, f"9:{SHA}"], env_extra={"STUB_DEPLOY": "completed", "STUB_CHECKS_RC": "1"})
        self.assertEqual(result.returncode, 1)
        self.assertIn("STOP prev deploy unknown: could not read main CI", result.stdout)
        self.assertNotIn("not success", result.stdout)
        self.assertNotIn("-X PUT", log)

    def test_unreadable_main_checks_after_a_merge_say_unknown(self):
        result, log = self.run_script(["-", f"9:{SHA}"], env_extra={"STUB_DEPLOY": "completed", "STUB_MAIN_RC": "1"})
        self.assertEqual(result.returncode, 1)
        self.assertIn("STOP after 9: deploy unknown: could not read main CI", result.stdout)
        self.assertNotIn("deploy not success", result.stdout)
        self.assertNotIn("ALL-DONE", result.stdout)

    def test_unreadable_checks_stop_after_three_tries(self):
        result, log = self.run_script(["-", f"9:{SHA}"], env_extra={"STUB_CHECKS_RC": "1"})
        self.assertEqual(result.returncode, 1)
        self.assertIn("STOP 9 cannot read checks", result.stdout)
        self.assertEqual(log.count("check-runs"), 3)
        self.assertNotIn("-X PUT", log)

    def test_bad_prev_stops_before_any_call(self):
        result, log = self.run_script(["prevsha", f"9:{SHA}"])
        self.assertEqual(result.returncode, 2)
        self.assertIn("STOP bad prev prevsha", result.stdout)
        self.assertEqual(log, "")

    def test_empty_config_key_is_refused(self):
        result, log = self.run_script(["-", f"9:{SHA}"], cfg_extra={"": 1})
        self.assertEqual(result.returncode, 2)
        self.assertIn('STOP config "" refused', result.stdout)
        self.assertEqual(log, "")

    def test_threads_path_comes_from_config(self):
        result, log = self.run_script(["-", f"9:{SHA}"], head="b" * 40, extra={"threadsPath": "pulls/{pr}/threads"})
        self.assertIn("repos/example/app/pulls/9/threads", log)


class TrackerKey(unittest.TestCase):
    """tracker is a known key of merge-at-sha.sh: a config with it is not refused; a typo still is."""

    run_script = MergeAtShaTest.run_script

    def test_tracker_is_a_known_key(self):
        result, _ = self.run_script(["-", f"9:{SHA}"], extra={"quietSeconds": "x"}, cfg_extra={"tracker": "example/board"})
        self.assertIn("STOP deploy.quietSeconds must be", result.stdout)
        self.assertNotIn("refused", result.stdout)

    def test_a_misspelt_tracker_key_is_still_refused(self):
        result, _ = self.run_script(["-", f"9:{SHA}"], cfg_extra={"trackr": "example/board"})
        self.assertIn("STOP config trackr refused", result.stdout)


if __name__ == "__main__":
    unittest.main()
