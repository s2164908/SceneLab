"""Unattended operation of the one GPU worker (stage 3 WS-E: S3-B06, S3-B07, S3-B11).

``worker_lock`` is the worker lock every Unity launch takes (the lanes' runbook, rule 3); ``daemon`` runs
``scenelab benchmark`` campaigns in chunks under it, recovering interrupted chunks at boot; ``integrity``
writes the daily integrity report and morning summary, pooled and outcome-blind.
"""
