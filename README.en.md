<!-- yunshu-summary:c636e8be9784f3bd3334d024a357ae74c48de289f685117eab953e1f31f9317c -->
Yunshu 4.5.0 features, offline checks for agent handoffs, test results and license.
<!-- /yunshu-summary -->
![Yunshu. Project memory for AI agents.](docs/images/yunshu.jpg)

[中文](README.md) · [Agent index](llms.txt) · [Test results](docs/verification.md) · [Noncommercial license](LICENSE)

# Yunshu

Yunshu gives an AI coding assistant a way to pick up a project in a new conversation. It records the goal, acceptance criteria, next action and fingerprints of tracked files in the project. When files change, the assistant can see which ones need another look.

## What changed in 4.5.0

[Check a conclusion](references/self-check.md) against a counterexample, spot shared evidence and trace findings affected by a changed input. [Table lookups](references/table-lookup.md) preserve the selected column, measurement, conditions and notes. [Project handoffs](references/mcp-runtime.md) surface relevant completed work, while the [optional growth workflow](workflows/growth.md) keeps personal notes separate and requires consent.

## Try breaking a handoff

Yesterday's quote was CNY 120. Today the same file says CNY 190. Should a fresh session trust the previous check?

![The recorded quote is 120. Changing one digit to 190 stops recovery. Restoring the original bytes lets the same task resume.](docs/images/quote.png)

Download the repository, open its root directory and run this with Python 3.10 or later. The example uses only the standard library and runs offline.

```sh
python examples/quote.py
```

The [example](examples/quote.py) makes a temporary project and starts a fresh CLI process for every operation. Look for four lines starting with `PASS`.

| Event | Expected behavior |
| --- | --- |
| A new process takes over | It retrieves the saved checkpoint and next action. |
| A stale session tries to write | The write fails and the latest checkpoint survives. |
| One digit changes in `quote.txt` | Recovery stops and inspection identifies the file. |
| The original bytes are restored | The same checkpoint can be resumed. |

SHA-256 detects a change to a tracked file. Deciding which price is right remains a review decision. If 190 is the correct new price, keep it and record a fresh verification.

## Use it with a coding agent

Keep the Yunshu folder separate from your project. Give an assistant with local file and Python access the path to [SKILL.md](SKILL.md). You can put that path in your project's agent instructions for future sessions.

> Read the Yunshu skill. Add a date filter to the CSV export. Check existing progress first. Record the goal and acceptance criteria. Verify an included row, an excluded row and the existing unfiltered export.

In the next session, try this request in the same project.

> Resume the CSV filter task with Yunshu. Check the tracked files before relying on the previous result, then continue the next step.

Project history lives in `.yunshu/`. Keep it, your personal library and local settings private. The repository ships the core skill, CLI, MCP server, templates and tests. Host plugins and model services are configured separately. The optional autonomous builder sends inputs to a configured model and runs checks in pinned Docker images.

[Optional example](examples/esp-labs-web.md) · Register an external ESP32-S3 lab guide in a separate library, check when it appears and remove it after the trial.

## Evidence and entry points

**376 distinct regression tests passed across two environments** on December 17, 2026. Windows passed 371. Five symlink tests skipped on Windows passed in a network-disabled Linux container. [Results by test](docs/results.csv) · [Reproduction](docs/verification.md)

[CLI reference](references/runtime.md) · [MCP server](scripts/yunshu_mcp.py) · [Project delivery](references/project-delivery.md) · [Changelog](CHANGELOG.md)

If Yunshu helped you pick up interrupted work, star the repository to find it again. Reports with a minimal, anonymized reproduction are welcome in Issues.

## License

Original Yunshu material is source-available under [PolyForm Noncommercial 1.0.0](LICENSE). Use, modification and distribution are subject to its terms. Commercial use requires separate permission. [Third-party materials](THIRD_PARTY_NOTICES.md) retain their own licenses.
