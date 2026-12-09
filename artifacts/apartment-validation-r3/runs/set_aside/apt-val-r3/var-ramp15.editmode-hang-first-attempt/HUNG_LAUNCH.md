# A hung launch: var-ramp15's first r3 attempt (22 Oct 2026, 17:01)

The EditMode editor of this launch stalled after its initial asset refresh ("Unloading 55 Unused Serialized files", no
test started). The suite stopped it at its 900 s timeout ("IPC stream failed to read"). It hung before the
project-load marker, so no test and no episode ran. The run was repeated unchanged after the batch
(`apt-val-r3/var-ramp15`), and that repeat is the run judged.

- `build_phases.json`, `build_receipt.json`, `editmode.log`: what the run directory held.
- `workspace_out/`: the rest of the editor workspace's `out/` (`var/ws/69aeb2a2/out`): the Build's `editor.log` and the
  empty process logs.
- `workspace_logs/`: the workspace's `Logs/`.

The logs were copied on 23 Oct after lane C's hang scan found the workspace, and the 1.8 GB workspace was then removed.
Lane C is making such hangs a counted infrastructure reason, with a watchdog. Its cause is recorded in
`fixtures/v2/apartment_v1/revisions.json` (`aside_runs`).
