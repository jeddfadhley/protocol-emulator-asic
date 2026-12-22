#!/usr/bin/env python3
"""Print the Python heredoc of one step of a workflow file, unchanged, so the public
gl-timed.yaml's own test plan and violation classifier run here as they do on GitHub.

  python3 ghstep.py WORKFLOW.yaml JOB "STEP NAME" > step.py
"""
import sys
import textwrap

import yaml

wf = yaml.safe_load(open(sys.argv[1]))
steps = wf["jobs"][sys.argv[2]]["steps"]
run = [s for s in steps if s.get("name") == sys.argv[3]][0]["run"]
body = run.split("<<'EOF'", 1)[1].split("\n", 1)[1]
body = body.rsplit("\nEOF", 1)[0]
sys.stdout.write(textwrap.dedent(body) + "\n")
