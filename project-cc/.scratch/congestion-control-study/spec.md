# TCP Congestion Control Study: Assignment Plan

Status: ready-for-agent

## Problem Statement

The assignment requires six congestion-control experiments, analysis plots, and a README report. The groundwork, topology, runner, parsers, and validation are in place. E1 and E3–E6 have results; E2 data, analysis, plots, and report remain, followed by final report/submission review.

## Solution

Use this spec as the assignment-level index and source of shared completion requirements. Keep E1–E5 as separate experiment tickets, retain E6's design and completed result, and use a final integration ticket to check the README, plots, reproduction instructions, environment, explanations, and submission URL.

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

- E1–E5 have experiment-level tickets with raw-data, analysis, plotting, and README deliverables; E2 remains outstanding.
- E6's design, run, analysis, plots, and README section are already complete and are documented in `e6-spec.md`.
- Final report integration is blocked by E2. The project must not be described as fully assignment-complete until E2 and the final checklist are complete.
- The existing environment and validation work is treated as complete and is not recreated as a task.
- E7 is optional and excluded from the required work plan.

## Testing Decisions

- Validate the assignment docs end to end by comparing the spec and issue set with the PDF's E1–E6 requirements, report contents, reproduction guidance, and website-URL submission requirement.
- Check that E2 is reproducible and the final integration task reflects the actual E1–E6 completion state.
- Prior art is the existing E1–E5 issue set and the README progress tracker, environment table, validation results, experiment instructions, and report TODOs.

## Out of Scope

- Re-running completed E1, E3, E4, E5, or E6 experiments.
- Changing the validated network topology, experiment runner, or parsers.
- The optional E7 extension.
- Publishing the project website or submitting the URL on the student's behalf.

## Further Notes

The assignment handout is kept in the project folder for reference. E1 and E3–E6 results are present. E2 and final report/submission review remain before the deliverable is complete. E7 is optional.
