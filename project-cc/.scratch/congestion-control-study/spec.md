# TCP Congestion Control Study: Assignment Plan

Status: ready-for-agent

## Problem Statement

The assignment requires a set of congestion-control experiments, analysis plots, and a README report. The groundwork, topology, runner, parsers, and validation are in place, and E1–E5 already have separate experiment tickets. The remaining active work needs a shared scope and a final report/submission checklist; E6 is still required but deferred for now.

## Solution

Use this spec as the assignment-level index and source of shared completion requirements. Keep E1–E5 as separate full-deliverable tickets. Add a final integration ticket that checks the README, plots, reproduction instructions, environment, explanations, and website URL submission requirement. E6 is required by the handout but is deliberately left unplanned for now.

## User Stories

1. As a project contributor, I want the assignment requirements and current completion state summarized in one place, so I can see the full scope without rereading the handout.
2. As a project contributor, I want E1–E5 to remain independently actionable experiment tickets, so the experiments can proceed without being bundled into one large task.
3. As a project contributor, I want E6's hypothesis, setup, and expected measurement defined before running it, so the experiment tests a clear congestion-control claim.
4. As a project contributor, I want E6's run, analysis, plot, and report tied to its approved design, so the experiment has a complete and reproducible result.
5. As a project contributor, I want a final report review after the experiments are complete, so the README covers every required result and explanation.
6. As a project contributor, I want every multi-trial result to show error bars and every plot to label axes with units, so the report meets the handout's presentation requirements.
7. As a project contributor, I want experiment commands, data naming, and plot regeneration instructions documented, so another person can reproduce the work.
8. As a project contributor, I want the VM environment and validation findings preserved in the report, so readers can assess the measurements and their limitations.
9. As a project contributor, I want significant trends and deviations explained through model assumptions or emulation artifacts, so the report interprets measurements rather than merely restating them.
10. As a student submitting the assignment, I want the final deliverable checked against the website-URL submission requirement, so the work is ready to submit when all required experiments are complete.

## Implementation Decisions

- This is a documentation and work-tracking change; it does not change experiment code, topology, or runner behavior.
- The five existing E1–E5 tickets remain the experiment-level tasks and already include raw-data, analysis, plotting, and README deliverables.
- E6 planning and execution are deferred at the user's request; no E6 tickets are part of this breakdown.
- Final report integration is blocked by E1–E5. The project must not be described as fully assignment-complete while E6 remains outstanding.
- The existing environment and validation work is treated as complete and is not recreated as a task.
- E7 is optional and excluded from the required work plan.

## Testing Decisions

- No runtime tests are needed for this documentation-only plan.
- Validate the assignment docs end to end by comparing the spec and issue set with the PDF's experiment requirements, report contents, reproduction guidance, and website-URL submission requirement.
- Check that the final integration task is blocked by the E1–E5 results and keeps deferred E6 visible as an outstanding assignment requirement.
- Prior art is the existing E1–E5 issue set and the README progress tracker, environment table, validation results, experiment instructions, and report TODOs.

## Out of Scope

- Implementing or running E1–E6 experiments.
- Changing the validated network topology, experiment runner, or parsers.
- The optional E7 extension.
- Publishing the project website or submitting the URL on the student's behalf.

## Further Notes

The assignment handout is kept in the project folder for reference. E1–E5 trial data and analysis results have not yet been collected; the existing README marks those experiments incomplete. E6 remains required by the handout and is deferred for now.
