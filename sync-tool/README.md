# sync-tool

Push-only file sync: copies config-listed source folders to one or more targets
(USB drive, network share, another disk). Windows + Linux. No state file —
compares mtime and size, rsync-style.

## Setup (once)

    npm install

Needs Node.js 18+.

## Use

    node sync.js example.sync.yaml              # copy new/changed files
    node sync.js example.sync.yaml --delete     # also remove stale target files
    node sync.js example.sync.yaml --dry-run    # show plan, write nothing
    node sync.js example.sync.yaml --yes        # skip the [y/N] prompt

Every run prints the plan (files to copy / delete / conflicts, total MB) and
waits for `y` before writing anything, unless `--yes`.

## Config (yaml)

    sources:
      - /WORK/RPG/Vault 2        # "/x" → C:\x on Windows, /x on Linux
    targets:
      - d:\                      # USB / removable
      - //server/share           # UNC (forward slashes) or \\server\share
    exclude:
      - "*.tmp"                  # optional extra globs

Each source folder lands at `<target>\<folder-name>\`. Copy `example.sync.yaml`
and edit it.

## Rules

- **Copy** when the target file is missing, size differs, or the source is newer.
- **Conflict** — target file is *newer* than source → skipped and reported at
  the end. Edit the source to win, or fix the target by hand. Never overwritten,
  never deleted.
- **`--delete`** removes target files that no longer exist in the source.
  Conflicts are never deleted.
- Skipped automatically: `Thumbs.db`, `desktop.ini`, `.DS_Store`, `~$*` (Word
  lock files), plus your `exclude:` globs.
- mtimes within ±2s count as identical (FAT/exFAT USB drives have 2s timestamp
  resolution). Note: a USB drive that changes timezone/DST offset between runs
  may look all-new once; one re-copy fixes it.

## Scheduled runs (optional, manual by default)

Windows Task Scheduler, daily 21:00:

    schtasks /create /tn rpgsync /tr "node C:\path\to\sync.js C:\path\to\conf.yaml --yes" /sc daily /st 21:00

Linux cron:

    0 21 * * * cd /path/to/sync-tool && node sync.js conf.yaml --yes

## Tests

    npm test

---

_Assisted-by: pi (GLM 5.3, thinking: high)_
