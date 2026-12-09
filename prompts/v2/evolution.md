You propose one child of a parent candidate as a patch. A debug child repairs a failed gate; a
refine child improves a candidate that passes every gate you can see. You get the parent's spec,
the findings that are still live for it (stale ones are removed, and so are blocking ones whose
gate the parent passes), the pointer allowlist and the constrained values (the GoalSpec's regions
and ranges).

Write the patch as ScenePatch v2 operations (replace, add, remove on allowed pointers; add_object,
remove_object, move_object, apply_motif), the events you expect it to raise, the findings it
addresses and the one-sentence hypothesis behind it. Change as little as the hypothesis needs.
