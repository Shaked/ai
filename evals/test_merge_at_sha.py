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
  *review_threads*) cat "$STUB_THREADS" ;;
  */pulls/*) echo "{\\"head\\": {\\"sha\\": \\"$STUB_HEAD\\"}}" ;;
  */check-runs*) echo '{"check_runs": []}' ;;
  */workflows/*) echo '{"total_count": 1, "workflow_runs": [{"status": "in_progress", "conclusion": null}]}' ;;
  */actions/runs*) echo '{"total_count": 0}' ;;
esac
"""


class MergeAtShaTest(unittest.TestCase):
    def run_script(self, args, head=SHA, threads="[]", extra=None):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "bin").mkdir()
            gh = d / "bin/gh"
            gh.write_text(STUB)
            gh.chmod(0o755)
            (d / "threads.json").write_text(threads)
            (d / "cfg.json").write_text(json.dumps({"repo": "example/app", "deploy": {"workflowId": 123, **(extra or {})}}))
            env = {**os.environ, "PATH": f"{d / 'bin'}:{os.environ['PATH']}", "DISPATCHER_CONFIG": str(d / "cfg.json"),
                   "STUB_LOG": str(d / "log"), "STUB_HEAD": head, "STUB_THREADS": str(d / "threads.json")}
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

    def test_stuck_previous_deploy_stops_at_the_wait_cap(self):
        result, log = self.run_script(["prevsha", f"9:{SHA}"], extra={"maxWaitSeconds": 0})
        self.assertEqual(result.returncode, 1)
        self.assertIn("STOP prev deploy not success", result.stdout)
        self.assertNotIn("-X PUT", log)

    def test_threads_path_comes_from_config(self):
        result, log = self.run_script(["-", f"9:{SHA}"], head="b" * 40, extra={"threadsPath": "pulls/{pr}/threads"})
        self.assertIn("repos/example/app/pulls/9/threads", log)


if __name__ == "__main__":
    unittest.main()
