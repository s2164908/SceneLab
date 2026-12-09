# S3-B03, E2's half: the warm Library snapshot check (r2), cold source pages, 2026-10-16

The same check as `../tp1-snapshot-check-r1/`, on the same workspace (the kept workspace of the S-URP series: `Library/` of
`UnityProjectV2/`, 1,745,498,918 bytes in 28,394 files, tree hash `88fe866f...`, equal to r1's), with the new `--cold`
option of `scripts/unity_v2_snapshot_check.py`. Before every timed copy it flushes writeback and drops every source
file's cached pages with `posix_fadvise(..., DONTNEED)` (28,394 files; no privilege needed). The inode and directory
caches stay warm, so this is a lower bound on a truly cold copy (after a reboot the 28,394 lookups cost more). r1 copied from
the page cache the hash pass had just filled and took 4.5 to 6.2 s.

**Result** (`summary.json`, five copies; the copy equals the source): **9.40, 9.64, 9.67, 10.97 and 12.37 s**. The best is
inside the 10 s target of S3-B32 (05 §11) and the slowest is not; `within_target` is now judged on the slowest copy,
because a job pays the copy it gets, so it reads `false`. A first run of three copies the same way gave 9.72, 9.36 and 10.53 s.

Limits and reading. (1) The pilot (`s3-co-pilot`) was running a chunk on the same NVMe and CPU during both runs (load
average 5), which probably adds to the spread; the copy is I/O and metadata bound, not GPU. (2) One workspace, one disk.
(3) The target is not a hard failure here, it is at the line: **a cold warm-Library copy costs about 10 s, twice the page-cache
copy**, so the plan's "warm job <= 120 s" budget carries a 10 s start-up on a cold cache, and the snapshot check should be repeated
on a quiet worker (the 8 h soak night, Mon 9 Nov) and again when the catalogue is frozen (the Library grows with the
imported assets). If it stays above 10 s, the options are a smaller snapshot (drop `Library/Bee` and the editor's cache
folders a job rebuilds), a reflink or hard-link copy on a filesystem that supports it (ext4 does not reflink), or accepting
the 10 s against the job's budget; that is S3-B32's call.
