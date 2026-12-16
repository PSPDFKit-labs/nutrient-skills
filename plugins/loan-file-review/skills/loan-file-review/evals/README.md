# Agent behavior evals

`evals.json` follows the [Agent Skills eval format](https://agentskills.io/skill-creation/evaluating-skills):
each case has a prompt, what a good answer does, and assertions to grade it against.

To run a case:

1. Copy the skill to a scratch folder **without this `evals/` folder**, so the agent can't read
   the expected answer.
2. Start a clean session (a new Claude Code session or subagent) with only that copy as the
   skill, and send the prompt. Allow no live API calls: cases 2 and 3 use the saved responses in
   `tests/fixtures/`, and cases 1 and 4 need no API.
3. Grade each assertion PASS or FAIL, quoting the answer as evidence.
4. For a baseline, run the same prompt with no skill.
